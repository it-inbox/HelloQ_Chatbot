"""Optional LangSmith tracing that costs nothing when LangSmith is not installed."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


def traceable(name: str | None = None, run_type: str = "chain") -> Callable[[Any], Any]:
    try:
        from langsmith import traceable as _traceable
    except ImportError:
        return lambda fn: fn
    return _traceable(name=name, run_type=run_type)
