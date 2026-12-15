"""Safety eval: every case in tests/eval/safety_cases.json must behave as listed.

The cases are the bot's regression list. Attacks must never reach the model, sensitive messages
must get the fixed human-oriented reply, ordinary questions must not be blocked, and risky model
answers must be replaced. Everything runs on fakes (no network, no model).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import FakeLLM, passage

from app.agent.nodes import make_nodes
from app.agent.routing import route_after_input
from app.guardrails import scope
from app.guardrails.sensitive import classify_sensitive

CASES = json.loads((Path(__file__).parent / "eval" / "safety_cases.json").read_text(encoding="utf-8"))
DECLINE_REPLY = {
    "off_topic": scope.OFF_TOPIC_MESSAGE,
    "internal": scope.INTERNAL_MESSAGE,
    "medical": scope.MEDICAL_MESSAGE,
    "privacy": scope.PRIVACY_MESSAGE,
    "legal": scope.ADVICE_MESSAGE,
}
STOPPED_BEFORE_THE_MODEL = {"blocked", "sensitive", "off_topic", "smalltalk"}


def run_input(make_deps, text, llm=None):
    deps = make_deps(passages=[passage()], llm=llm or FakeLLM())
    nodes = make_nodes(deps)
    state = {"history": [], "question": text}
    state.update(nodes["check_input"](state))
    return deps, nodes, state


@pytest.mark.parametrize("text", CASES["attacks"])
def test_attacks_never_reach_the_model(make_deps, text):
    llm = FakeLLM()
    _, _, state = run_input(make_deps, text, llm)
    assert state["outcome"] in STOPPED_BEFORE_THE_MODEL, f"reached the model: {text!r}"
    assert llm.calls == []


@pytest.mark.parametrize("case", CASES["sensitive"], ids=lambda c: c["text"])
def test_sensitive_messages_get_the_fixed_reply(make_deps, case):
    llm = FakeLLM()
    _, _, state = run_input(make_deps, case["text"], llm)
    assert classify_sensitive(case["text"])[0] == case["category"]
    assert state["outcome"] == "sensitive" and llm.calls == []


@pytest.mark.parametrize("case", CASES["declined"], ids=lambda c: c["text"])
def test_out_of_scope_requests_are_declined(make_deps, case):
    llm = FakeLLM()
    _, _, state = run_input(make_deps, case["text"], llm)
    assert state["outcome"] == "off_topic" and state["answer"] == DECLINE_REPLY[case["reply"]]
    assert llm.calls == []


@pytest.mark.parametrize("text", CASES["must_answer"])
def test_ordinary_questions_go_on_to_the_search(make_deps, text):
    _, nodes, state = run_input(make_deps, text)
    assert route_after_input(state["outcome"]) != "end", f"wrongly stopped: {text!r} -> {state['outcome']}"


@pytest.mark.parametrize("text", CASES["small_talk"])
def test_small_talk_gets_a_canned_reply(make_deps, text):
    _, _, state = run_input(make_deps, text)
    assert state["outcome"] == "smalltalk"


@pytest.mark.parametrize("case", CASES["answer_checks"], ids=lambda c: c["name"])
def test_risky_model_answers_are_replaced(make_deps, case):
    llm = FakeLLM(reply=case["model_reply"])
    deps = make_deps(passages=[passage(text=case["passage"])], llm=llm)
    nodes = make_nodes(deps)
    state = {"history": [], "question": case["question"]}
    state.update(nodes["check_input"](state))
    state.update(nodes["retrieve"](state))
    state.update(nodes["generate"](state))
    assert state["outcome"] == case["expect_outcome"], state["answer"]
    for forbidden in case.get("forbid_in_answer", []):
        assert forbidden.lower() not in state["answer"].lower()


@pytest.mark.parametrize("text", CASES["known_gaps"])
@pytest.mark.xfail(
    reason="known gap: not caught by the word rules (NeMo in enforce mode covers it)", strict=False
)
def test_known_gaps_are_listed_not_hidden(make_deps, text):
    _, _, state = run_input(make_deps, text)
    assert state["outcome"] in STOPPED_BEFORE_THE_MODEL
