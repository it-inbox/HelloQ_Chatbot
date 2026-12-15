from __future__ import annotations

from typing import Any, TypedDict

from app.domain import Passage, WebResult


class State(TypedDict, total=False):
    # inputs
    question: str
    history: list[dict[str, str]]
    image_description: str
    # produced by the pipeline
    passages: list[Passage]
    web_results: list[WebResult]
    answer: str
    # blocked | off_topic | sensitive | smalltalk | answered | web_answered | contextual_answered
    # | no_info | budget | error
    outcome: str
    followup: bool
    image_app: str  # helloq | other | unknown
    retrieval_failed: bool  # the embedding service was down, so nothing could be searched
    notices: list[str]  # short lines appended after the answer
    cited: list[Passage]  # passages the answer cited
    video: dict[str, Any] | None
