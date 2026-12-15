from __future__ import annotations

import logging

# NeMo logs every prompt and answer at INFO, which would put visitor messages in the logs.
NOISY_PRIVATE = ("nemoguardrails",)


def quiet_private_loggers() -> None:
    for name in NOISY_PRIVATE:
        logging.getLogger(name).setLevel(logging.WARNING)


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    for noisy in ("httpx", "httpcore", "urllib3", "sentence_transformers", "pymongo", *NOISY_PRIVATE):
        logging.getLogger(noisy).setLevel(logging.WARNING)
