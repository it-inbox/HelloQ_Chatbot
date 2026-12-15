"""Check that real questions retrieve the right content (recall@k).

    python -m scripts.eval_retrieval evals/golden.json

Each case: {"question": "...", "expect_url_contains": "/pricing"}
        or {"question": "...", "expect_text_contains": "read receipts"}
Run it after every change to chunking, the embedding model or the thresholds.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.ingestion.pipeline import connect_services
from app.services.retriever import KnowledgeRetriever


def hit(passages: list, case: dict) -> bool:
    for passage in passages:
        if case.get("expect_url_contains") and case["expect_url_contains"] in (passage.url or ""):
            return True
        if case.get("expect_text_contains") and case["expect_text_contains"].lower() in passage.text.lower():
            return True
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("cases", type=Path)
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args(argv)

    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    embedder, store, _ = connect_services()
    retriever = KnowledgeRetriever(embedder, store, min_score=0.0)

    hits = 0
    for case in cases:
        passages = retriever.search(case["question"], args.top_k)
        ok = hit(passages, case)
        hits += ok
        best = max((p.score for p in passages), default=0.0)
        print(f"{'PASS' if ok else 'FAIL'}  best={best:.2f}  {case['question']}")
    print(f"\nrecall@{args.top_k}: {hits}/{len(cases)} = {hits / max(1, len(cases)):.0%}")
    return 0 if hits == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
