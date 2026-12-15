from __future__ import annotations

import logging
import time

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request

from app.agent.prompts import BUDGET_MESSAGE
from app.agent.sources import build_sources
from app.api.deps import (
    Principal,
    client_ip,
    enforce,
    get_container,
    require_principal,
    require_ready,
)
from app.api.schemas import ChatRequest, ChatResponse
from app.guardrails.input import PARTIAL_NOTICE
from app.infra.abuse import LOCKED_MESSAGE
from app.infra.security import short_hash
from app.services.images import ImageError, validate_data_url

logger = logging.getLogger(__name__)
router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    request: Request,
    background: BackgroundTasks,
    principal: Principal = Depends(require_principal),
) -> ChatResponse:
    container = get_container(request)
    require_ready(container)

    ip = client_ip(request)
    enforce(container, container.limits.chat_session_minute, principal.session_id)
    enforce(container, container.limits.chat_ip_minute, ip)
    enforce(container, container.limits.chat_ip_day, ip)

    question = payload.message.strip()
    if not question:
        raise HTTPException(400, "Please type a question.")
    if container.abuse is not None and container.abuse.locked(principal.session_id):
        raise HTTPException(429, LOCKED_MESSAGE, headers={"Retry-After": "600"})

    started = time.perf_counter()
    session_id = principal.session_id
    history = container.history.load(session_id)

    image_description = ""
    if payload.image_data:
        try:
            validate_data_url(payload.image_data)
        except ImageError as exc:
            raise HTTPException(400, str(exc)) from exc
        if not container.budget.consume():
            raise HTTPException(503, BUDGET_MESSAGE)
        try:
            image_description = container.groq.describe_image(payload.image_data)
        except Exception:
            logger.exception("Image description failed")
            raise HTTPException(
                502,
                "I couldn't read that image. Please try again or describe the problem in text.",
            ) from None

    def log_turn(answer: str, outcome: str, top_score: float, sources: list, video, cached: bool) -> None:
        if container.recorder is None:
            return
        background.add_task(
            container.recorder.record,
            conv_id=conv_id,
            session_id=session_id,
            question=question,
            answer=answer,
            outcome=outcome,
            top_score=top_score,
            sources=sources,
            video_id=(video or {}).get("id") if isinstance(video, dict) else None,
            cached=cached,
            has_image=bool(payload.image_data),
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    conv_id = container.recorder.conversation_id(session_id) if container.recorder else ""

    cacheable = not history and not payload.image_data
    if cacheable:
        hit = container.cache.get(question)
        if hit:
            container.history.append_exchange(session_id, question, hit["answer"], grounded=True)
            log_turn(
                hit["answer"], "answered", 0.0, hit.get("sources", []), hit.get("recommended_video"), True
            )
            return ChatResponse(**{**hit, "cached": True})

    try:
        state = container.graph.invoke(
            {"question": question, "history": history, "image_description": image_description}
        )
    except Exception:
        logger.exception("Chat pipeline failed")
        raise HTTPException(
            502, "The assistant is temporarily unavailable. Please try again in a moment."
        ) from None

    outcome = state.get("outcome", "")
    answer = state.get("answer", "")
    question = state.get("question") or question  # the cleaned text: no secrets, no injection clause
    if container.abuse is not None and (outcome == "blocked" or PARTIAL_NOTICE in answer):
        container.abuse.strike(session_id)
    result = {
        "answer": answer,
        "sources": build_sources(state, container.settings.min_context_score),
        "recommended_video": state.get("video"),
    }

    if outcome != "blocked":
        grounded = outcome in ("answered", "contextual_answered")
        container.history.append_exchange(session_id, question, answer, grounded=grounded)
    if cacheable and outcome == "answered" and not state.get("notices"):
        container.cache.put(question, result)

    top_score = max((p.score for p in state.get("passages", [])), default=0.0)
    log_turn(answer, outcome, top_score, result["sources"], result["recommended_video"], False)
    logger.info(
        "chat session=%s outcome=%s top_score=%.2f sources=%d image=%s ms=%d%s",
        short_hash(session_id),
        outcome,
        top_score,
        len(result["sources"]),
        bool(payload.image_data),
        (time.perf_counter() - started) * 1000,
        f" q={question[:120]!r}" if container.settings.log_questions else "",
    )
    return ChatResponse(**result)


@router.post("/chat/reset", status_code=204)
def reset_chat(request: Request, principal: Principal = Depends(require_principal)) -> None:
    """Forget this visitor's conversation history ("New chat")."""
    container = get_container(request)
    container.history.clear(principal.session_id)
    if container.recorder:
        container.recorder.forget(principal.session_id)
