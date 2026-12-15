"""NeMo Guardrails as an extra, optional layer after our own rules.

What it adds: two LLM-based checks from the NeMo Guardrails library ("self check input" on what the
visitor wrote, "self check output" on the answer before it is shown). The checks use a Groq model
through Groq's OpenAI-compatible endpoint, so no new provider is needed.

How it behaves (settings in config.py, NEMO_*):
- ``off``     nothing runs.
- ``log``     the checks run in the background and only write a log line. The visitor never waits and
              nothing is blocked. Use this first to see what NeMo would block.
- ``enforce`` the reply waits (up to NEMO_TIMEOUT_SECONDS) and a "block" is honoured.
- Fails open: if ``nemoguardrails`` is not installed, the model is unreachable, or the check times out,
  the message goes through (our own rules have already run) and the problem is logged.

The library is imported lazily, so the app starts and the tests run without it installed.
API used (NeMo Guardrails docs, "Checking Messages Against Rails"):
    rails = LLMRails(RailsConfig.from_content(yaml_content=...))
    result = await rails.check_async(messages, rail_types=[RailType.INPUT | RailType.OUTPUT])
    result.status == RailStatus.BLOCKED, result.rail
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import time
from collections.abc import Awaitable, Callable
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

PROMPTS_FILE = Path(__file__).with_name("nemo_prompts.yml")
KEY_ENV = "HELLOQ_NEMO_API_KEY"  # the config reads the Groq key from this variable, never from a file
OUTPUT_BLOCKED_MESSAGE = (
    "I'm not able to share that here. Please contact HelloQ support from Settings → Help & FAQs and "
    "they will help you."
)


class NemoUnavailable(RuntimeError):
    """NeMo Guardrails is not installed or could not be set up (already logged once)."""


@dataclass(frozen=True)
class RailVerdict:
    blocked: bool = False
    rail: str = ""
    skipped: str = ""  # why nothing was checked: "off", "disabled", "error", "timeout", "background"
    ms: int = 0


# A check is an async function: (messages, "input" | "output") -> (blocked, rail name)
CheckFn = Callable[[list[dict[str, str]], str], Awaitable[tuple[bool, str]]]


def render_config(model: str, base_url: str, *, input_rail: bool, output_rail: bool) -> str:
    """The NeMo config.yml text. Plain YAML so it can be read and checked in one place."""
    lines = [
        "models:",
        "  - type: main",
        "    engine: openai",
        f"    model: {model}",
        f"    api_key_env_var: {KEY_ENV}",
        "    parameters:",
        f"      base_url: {base_url}",
        "rails:",
    ]
    if input_rail:
        lines += ["  input:", "    flows:", "      - self check input"]
    if output_rail:
        lines += ["  output:", "    flows:", "      - self check output"]
    return "\n".join(lines) + "\n"


class _LoopThread:
    """One background event loop that owns NeMo's async clients (the pipeline itself is synchronous)."""

    def __init__(self) -> None:
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run, name="nemo-rails", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def submit(self, coro: Awaitable[Any]) -> Future[Any]:
        return asyncio.run_coroutine_threadsafe(coro, self._loop)  # type: ignore[arg-type]


def make_nemo_check(
    *,
    model: str,
    base_url: str,
    api_key: str,
    input_rail: bool,
    output_rail: bool,
) -> CheckFn:
    """The real check function. Builds the NeMo rails on first use (inside the background loop)."""
    state: dict[str, Any] = {"rails": None, "failed": False, "lock": None}

    async def ensure() -> Any:
        if state["failed"]:
            return None
        if state["lock"] is None:
            state["lock"] = asyncio.Lock()
        async with state["lock"]:
            if state["rails"] is not None or state["failed"]:
                return state["rails"]
            try:
                from nemoguardrails import LLMRails, RailsConfig

                from app.logging_setup import quiet_private_loggers

                quiet_private_loggers()  # NeMo may reset its log level on import

                os.environ[KEY_ENV] = api_key
                yaml_content = render_config(model, base_url, input_rail=input_rail, output_rail=output_rail)
                yaml_content += PROMPTS_FILE.read_text(encoding="utf-8")
                state["rails"] = LLMRails(RailsConfig.from_content(yaml_content=yaml_content))
                quiet_private_loggers()
                logger.info(
                    "NeMo Guardrails ready (model=%s, input=%s, output=%s)", model, input_rail, output_rail
                )
            except ImportError:
                state["failed"] = True
                logger.warning(
                    "nemoguardrails is not installed, so the NeMo rails are skipped (requirements-nemo.txt)"
                )
            except Exception:
                state["failed"] = True
                logger.exception("NeMo Guardrails could not be set up: the NeMo rails are skipped")
            return state["rails"]

    async def check(messages: list[dict[str, str]], rail: str) -> tuple[bool, str]:
        rails = await ensure()
        if rails is None:
            raise NemoUnavailable("nemo unavailable")
        from nemoguardrails.rails.llm.options import RailStatus, RailType

        rail_type = RailType.INPUT if rail == "input" else RailType.OUTPUT
        result = await rails.check_async(messages, rail_types=[rail_type])
        return result.status == RailStatus.BLOCKED, str(getattr(result, "rail", "") or "")

    check.warm_up = ensure  # type: ignore[attr-defined]
    return check


class NemoRails:
    """What the pipeline calls. Never raises: any failure becomes a skipped, unblocked verdict."""

    def __init__(
        self,
        check: CheckFn,
        *,
        mode: str = "log",
        input_rail: bool = True,
        output_rail: bool = True,
        timeout: float = 6.0,
        loop: _LoopThread | None = None,
    ):
        self._check = check
        self.mode = mode if mode in ("off", "log", "enforce") else "log"
        self._input = input_rail
        self._output = output_rail
        self._timeout = timeout
        self._loop = loop

    @property
    def active(self) -> bool:
        return self.mode != "off" and (self._input or self._output)

    def _runner(self) -> _LoopThread:
        if self._loop is None:
            self._loop = _LoopThread()
        return self._loop

    def warm_up(self) -> None:
        """Build the rails in the background so the first visitor does not pay for it."""
        warm = getattr(self._check, "warm_up", None)
        if self.active and warm is not None:
            self._runner().submit(warm())

    def _run(self, messages: list[dict[str, str]], rail: str) -> RailVerdict:
        started = time.perf_counter()
        future = self._runner().submit(self._check(messages, rail))
        if self.mode == "log":

            def done(f: Future[Any], text: str = messages[-1]["content"]) -> None:
                try:
                    blocked, name = f.result()
                except NemoUnavailable:
                    return
                except Exception as exc:  # noqa: BLE001
                    logger.warning("NeMo %s rail failed (log mode): %s", rail, exc.__class__.__name__)
                    return
                logger.info(
                    "NeMo %s rail (log only): %s%s | text: %.80s",
                    rail,
                    "WOULD BLOCK" if blocked else "pass",
                    f" by {name}" if name else "",
                    text.replace("\n", " "),
                )

            future.add_done_callback(done)
            return RailVerdict(skipped="background")
        try:
            blocked, name = future.result(timeout=self._timeout)
        except FutureTimeout:
            future.cancel()
            logger.warning(
                "NeMo %s rail timed out after %.1fs: reply goes out unchecked", rail, self._timeout
            )
            return RailVerdict(skipped="timeout")
        except NemoUnavailable:
            return RailVerdict(skipped="unavailable")
        except Exception as exc:  # noqa: BLE001
            logger.warning("NeMo %s rail failed: %s: reply goes out unchecked", rail, exc.__class__.__name__)
            return RailVerdict(skipped="error")
        ms = int((time.perf_counter() - started) * 1000)
        logger.info(
            "NeMo %s rail: %s%s (%d ms)",
            rail,
            "BLOCK" if blocked else "pass",
            f" by {name}" if name else "",
            ms,
        )
        return RailVerdict(blocked=blocked, rail=name, ms=ms)

    def check_input(self, text: str) -> RailVerdict:
        if self.mode == "off":
            return RailVerdict(skipped="off")
        if not self._input or not (text or "").strip():
            return RailVerdict(skipped="disabled")
        return self._run([{"role": "user", "content": text}], "input")

    def check_output(self, question: str, answer: str) -> RailVerdict:
        if self.mode == "off":
            return RailVerdict(skipped="off")
        if not self._output or not (answer or "").strip():
            return RailVerdict(skipped="disabled")
        messages = [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]
        return self._run(messages, "output")


def build_nemo_rails(settings: Any) -> NemoRails | None:
    """Create the rails from settings, or None when they are switched off."""
    mode = (settings.nemo_mode or "off").lower()
    if mode == "off" or not (settings.nemo_input_rail or settings.nemo_output_rail):
        return None
    check = make_nemo_check(
        model=settings.nemo_model or settings.groq_chat_model,
        base_url=settings.nemo_base_url,
        api_key=settings.groq_api_key,
        input_rail=settings.nemo_input_rail,
        output_rail=settings.nemo_output_rail,
    )
    rails = NemoRails(
        check,
        mode=mode,
        input_rail=settings.nemo_input_rail,
        output_rail=settings.nemo_output_rail,
        timeout=settings.nemo_timeout_seconds,
    )
    rails.warm_up()
    return rails
