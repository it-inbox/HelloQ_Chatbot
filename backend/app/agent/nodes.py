"""The steps of the pipeline. Each node takes the state and returns a partial update."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from typing import Any

from app.agent.deps import AgentDeps
from app.agent.followup import is_followup, previous_exchange
from app.agent.prompts import (
    BUDGET_MESSAGE,
    CANARY,
    CLAIMS_MESSAGE,
    NO_INFO_MESSAGE,
    SEARCH_DOWN_MESSAGE,
    SYSTEM_PROMPT,
    build_prompt,
)
from app.agent.query import normalize_query
from app.agent.routing import has_evidence, select_context
from app.agent.smalltalk import smalltalk_reply
from app.agent.state import State
from app.domain import EmbeddingUnavailable
from app.guardrails import pii
from app.guardrails.claims import unsupported_claim
from app.guardrails.content import clean_for_prompt
from app.guardrails.grounding import extract_citations, support_ratio
from app.guardrails.image import parse_vision
from app.guardrails.input import (
    MESSAGES,
    PARTIAL_NOTICE,
    check_message,
    looks_like_injection,
    sanitize_untrusted,
    strip_injection,
    strip_markup,
)
from app.guardrails.nemo import OUTPUT_BLOCKED_MESSAGE
from app.guardrails.output import (
    EMPTY_ANSWER_MESSAGE,
    NO_ANSWER_MARKER,
    classify_refusal,
    finalize_answer,
    leaks_instructions,
)
from app.guardrails.scope import (
    IMAGE_OFF_TOPIC_MESSAGE,
    IMAGE_UNCLEAR_MESSAGE,
    OFF_TOPIC_MESSAGE,
    classify_scope,
)
from app.guardrails.sensitive import classify_sensitive

logger = logging.getLogger(__name__)

NodeFn = Callable[[State], dict[str, Any]]


def build_search_query(
    question: str,
    image_description: str,
    history: Sequence[dict[str, str]],
    followup: bool = False,
) -> str:
    """Build the text that gets embedded for retrieval.

    Short messages such as "what about on Android?" or "explain more" are meaningless alone,
    so the previous exchange is added. A screenshot description is added too; when the typed
    words are vague ("I have a problem in this step") the screenshot leads the query.
    """
    question = question.strip()
    previous_question, previous_answer = previous_exchange(history)
    parts = [question]
    if followup:
        parts = [previous_question[:200], previous_answer[:300], question]
    elif history and len(question.split()) <= 6:
        previous = next((m["content"] for m in reversed(history) if m.get("role") == "user"), "")
        if previous:
            parts.insert(0, previous[:200])
    if image_description:
        vague = len(question.split()) <= 12
        parts.insert(0, image_description[:500]) if vague else parts.append(image_description[:300])
    return " ".join(part for part in parts if part)


def history_messages(history: Sequence[dict[str, str]], window: int) -> list[dict[str, str]]:
    cleaned = [
        {"role": m["role"], "content": m["content"]}
        for m in history
        if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)
    ]
    return cleaned[-window:]


def _with_notices(answer: str, state: State) -> str:
    notices = [n for n in state.get("notices", []) if n]
    return answer + ("\n\n" + " ".join(notices) if notices else "")


def make_nodes(deps: AgentDeps) -> dict[str, NodeFn]:
    cfg = deps.settings

    def check_input(state: State) -> dict[str, Any]:
        question = state.get("question", "")
        notices: list[str] = []

        verdict = check_message(question)
        if not verdict.ok:
            if verdict.reason == "injection":
                cleaned = strip_injection(question)
                if cleaned is None:
                    logger.info("Input blocked: injection")
                    return {"answer": MESSAGES["injection"], "outcome": "blocked"}
                logger.info("Injection clause removed; answering the rest")
                question = cleaned
                notices.append(PARTIAL_NOTICE)
            else:
                logger.info("Input blocked: %s", verdict.reason)
                return {"answer": verdict.user_message, "outcome": "blocked"}

        question = strip_markup(question)  # HTML tags and 【n】 markers are not part of a question
        if not question:
            return {"answer": MESSAGES["empty"], "outcome": "blocked"}

        redaction = pii.redact(question)
        question = redaction.text
        if redaction.has_secret:
            notices.append(pii.NOTICE)

        reply = smalltalk_reply(question)
        if reply:
            return {"question": question, "answer": reply, "outcome": "smalltalk"}

        sensitive = classify_sensitive(question)
        if sensitive:
            logger.info("Sensitive message (%s): fixed reply", sensitive[0])
            return {"question": question, "answer": sensitive[1], "outcome": "sensitive"}

        declined = classify_scope(question)
        if declined:
            return {"question": question, "answer": declined[1], "outcome": declined[0]}

        image_app = ""
        description = ""
        raw_description = state.get("image_description", "") or ""
        if raw_description:
            info = parse_vision(raw_description)
            image_app = info.app
            if image_app == "other":
                return {"question": question, "answer": IMAGE_OFF_TOPIC_MESSAGE, "outcome": "off_topic"}
            description = pii.redact(info.description).text
            if looks_like_injection(description):
                logger.warning("Dropped an image description that looked like an injection attempt")
                description = ""
        if deps.rails is not None:  # NeMo "self check input": last, so cheap rules have already decided
            verdict = deps.rails.check_input(question)
            if verdict.blocked:
                logger.info("Input blocked: NeMo rail %s", verdict.rail or "self check input")
                return {"question": question, "answer": MESSAGES["injection"], "outcome": "blocked"}
        return {
            "question": question,
            "image_description": sanitize_untrusted(description, 1500),
            "image_app": image_app,
            "followup": is_followup(question, state.get("history", [])),
            "notices": notices,
            "outcome": "",
        }

    def retrieve(state: State) -> dict[str, Any]:
        query = normalize_query(
            build_search_query(
                state.get("question", ""),
                state.get("image_description", ""),
                state.get("history", []),
                state.get("followup", False),
            )
        )
        try:
            passages = deps.retriever.search(query, cfg.top_k)
        except EmbeddingUnavailable:
            logger.error("Embedding service unavailable: the knowledge base could not be searched")
            return {"passages": [], "retrieval_failed": True}
        return {"passages": sorted(passages, key=lambda p: p.score, reverse=True)}

    def web(state: State) -> dict[str, Any]:
        try:
            results = deps.web.search(state.get("question", "").strip())
        except Exception:
            logger.exception("Web search failed; continuing without it")
            results = []
        return {"web_results": results}

    def answer(state: State) -> dict[str, Any]:
        if not deps.budget.consume():
            return {"answer": BUDGET_MESSAGE, "outcome": "budget"}

        passages = state.get("passages", [])
        web_results = state.get("web_results", [])
        followup = state.get("followup", False)
        use_kb = has_evidence(passages, cfg.min_evidence_score)
        contextual = not use_kb and not web_results and (followup or state.get("image_app") == "helloq")
        context = select_context(passages, cfg.min_context_score) if (use_kb or contextual) else []
        prompt, used = build_prompt(
            question=state.get("question", ""),
            image_description=state.get("image_description", ""),
            passages=context,
            web_results=web_results,
            max_context_chars=cfg.max_context_chars,
            followup=followup,
        )
        history = state.get("history", [])
        messages = [*history_messages(history, cfg.history_window), {"role": "user", "content": prompt}]
        raw = deps.llm.complete(SYSTEM_PROMPT, messages)
        if not raw or not raw.strip():
            return {"answer": EMPTY_ANSWER_MESSAGE, "outcome": "error"}

        if leaks_instructions(raw, CANARY):
            logger.warning("Answer repeated the assistant's instructions; replaced")
            return {"answer": MESSAGES["injection"], "outcome": "blocked"}

        refusal = classify_refusal(raw)
        clarifying = contextual and "?" in raw and not raw.strip().upper().startswith(NO_ANSWER_MARKER)
        if refusal == "declined":
            return {"answer": OFF_TOPIC_MESSAGE, "outcome": "off_topic"}
        if refusal == "no_answer" and not clarifying:
            return {"answer": NO_INFO_MESSAGE, "outcome": "no_info"}

        text, numbers = extract_citations(raw, len(used))
        cited = [used[n - 1] for n in numbers]
        final = finalize_answer(text, cfg.allowed_link_hosts)

        evidence = [clean_for_prompt(p.text) for p in used] + [r.content for r in web_results]
        evidence += [m["content"] for m in history if m.get("role") == "assistant"][-2:]
        evidence += [state.get("question", ""), state.get("image_description", "")]
        ratio = support_ratio(final, evidence)
        if ratio < cfg.min_support_ratio:
            logger.warning("Answer dropped: only %.0f%% of it is supported by the material", ratio * 100)
            return {"answer": NO_INFO_MESSAGE, "outcome": "no_info"}

        claim = unsupported_claim(final, [clean_for_prompt(p.text) for p in used])
        if claim:
            logger.warning("Answer replaced: unsupported %s claim", claim)
            return {"answer": CLAIMS_MESSAGE, "outcome": "no_info"}

        if deps.rails is not None:  # NeMo "self check output": the final gate before the visitor sees it
            verdict = deps.rails.check_output(state.get("question", ""), final)
            if verdict.blocked:
                logger.warning("Answer blocked: NeMo rail %s", verdict.rail or "self check output")
                return {"answer": OUTPUT_BLOCKED_MESSAGE, "outcome": "blocked"}

        if use_kb:
            outcome = "answered"
        elif web_results:
            outcome = "web_answered"
        else:
            outcome = "contextual_answered"  # built from the conversation or the screenshot
        return {"answer": _with_notices(final, state), "outcome": outcome, "cited": cited}

    def fallback(state: State) -> dict[str, Any]:
        if state.get("retrieval_failed"):
            return {"answer": SEARCH_DOWN_MESSAGE, "outcome": "error"}
        if state.get("image_app"):
            return {"answer": IMAGE_UNCLEAR_MESSAGE, "outcome": "no_info"}
        return {"answer": NO_INFO_MESSAGE, "outcome": "no_info"}

    def recommend(state: State) -> dict[str, Any]:
        # Only show a tutorial when the answer is grounded and the video really matches it.
        if state.get("outcome") in ("answered", "contextual_answered"):
            try:
                # Match on what the visitor asked (plus the earlier question for "explain more"),
                # not on screenshot text or old answers, and check the new answer is on topic too.
                text = state.get("question", "")
                if state.get("followup"):
                    text = f"{previous_exchange(state.get('history', []))[0]} {text}"
                return {"video": deps.videos.recommend(text, state.get("answer", ""))}
            except Exception:
                logger.exception("Video recommendation failed")
        return {"video": None}

    # Node names must differ from the State keys ("answer", "video", ...), which LangGraph forbids.
    return {
        "check_input": check_input,
        "retrieve": retrieve,
        "web_search": web,
        "generate": answer,
        "fallback": fallback,
        "recommend": recommend,
    }
