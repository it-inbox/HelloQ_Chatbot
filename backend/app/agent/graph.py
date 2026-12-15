"""Wires the nodes into a LangGraph.

check_input ──blocked/smalltalk────────────────────────────────► END
     │
     ▼
  retrieve ──strong evidence──► generate ─┐
     │                                    ├─► recommend ─► END
     ├─no evidence, follow-up or screenshot──► generate
     ├─no evidence, web on──► web_search ─► generate / fallback
     └─no evidence, web off─► fallback ───┘
"""

from __future__ import annotations

from typing import Any

from app.agent.deps import AgentDeps
from app.agent.nodes import make_nodes
from app.agent.routing import route_after_input, route_after_retrieval, route_after_web
from app.agent.state import State


def build_graph(deps: AgentDeps) -> Any:
    from langgraph.graph import END, StateGraph  # imported here so tests need not install it

    nodes = make_nodes(deps)
    cfg = deps.settings

    builder = StateGraph(State)
    for name, node in nodes.items():
        builder.add_node(name, node)

    builder.set_entry_point("check_input")

    builder.add_conditional_edges(
        "check_input",
        lambda state: route_after_input(state.get("outcome", "")),
        {"end": END, "retrieve": "retrieve"},
    )
    builder.add_conditional_edges(
        "retrieve",
        lambda state: route_after_retrieval(
            state.get("passages", []),
            cfg.min_evidence_score,
            deps.web.enabled,
            followup=state.get("followup", False),
            image_app=state.get("image_app", ""),
        ),
        {"answer": "generate", "web": "web_search", "fallback": "fallback"},
    )
    builder.add_conditional_edges(
        "web_search",
        lambda state: route_after_web(len(state.get("web_results", []))),
        {"answer": "generate", "fallback": "fallback"},
    )
    builder.add_edge("generate", "recommend")
    builder.add_edge("fallback", "recommend")
    builder.add_edge("recommend", END)

    return builder.compile()
