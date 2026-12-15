from datetime import UTC, datetime, timedelta

import pytest

from app.infra.kv import MemoryKV
from app.storage.memory import MemoryRepo
from app.storage.privacy import mask_pii, question_key
from app.storage.recorder import TurnRecorder
from app.storage.repository import fill_days, safe_outcome, since_days

NOW = datetime(2026, 11, 3, 15, 30, tzinfo=UTC)


def turn(conv="c1", outcome="answered", question="how do I hide my age?", ts=NOW, **kw):
    return {
        "turn_id": kw.pop("turn_id", f"{conv}-{ts.timestamp()}-{question[:5]}"),
        "conv_id": conv,
        "ts": ts,
        "session": "s",
        "question": question,
        "question_key": question_key(question),
        "answer": "a",
        "outcome": outcome,
        "top_score": kw.pop("top_score", 0.6),
        "sources": [],
        "video_id": None,
        "cached": kw.pop("cached", False),
        "has_image": kw.pop("has_image", False),
        "latency_ms": kw.pop("latency_ms", 1000),
        **kw,
    }


# ---------- privacy ----------
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("mail me at jane.doe+x@example.co.uk please", "mail me at [email] please"),
        ("call +91 98765 43210 now", "call [number] now"),
        ("card 4111 1111 1111 1111", "card [number]"),
        ("error 42 on step 3", "error 42 on step 3"),  # short numbers are kept
        ("I am 25 years old", "I am 25 years old"),
    ],
)
def test_mask_pii(raw, expected):
    assert mask_pii(raw) == expected


def test_mask_truncates_and_key_normalises():
    assert len(mask_pii("x" * 5000, 100)) <= 101
    assert question_key("  How   DO I  hide?  ") == "how do i hide?"


# ---------- dates ----------
def test_since_days_and_fill_days():
    start = since_days(3, NOW)
    assert start == datetime(2026, 11, 1, tzinfo=UTC)
    assert since_days(1, NOW) == datetime(2026, 11, 3, tzinfo=UTC)
    rows = fill_days(start, 3, {"2026-11-02": {"turns": 4, "no_info": 1}})
    assert [r["date"] for r in rows] == ["2026-11-01", "2026-11-02", "2026-11-03"]
    assert [r["turns"] for r in rows] == [0, 4, 0]


def test_safe_outcome_blocks_odd_field_names():
    assert safe_outcome("no_info") == "no_info"
    for bad in ("$where", "a.b", "", "x" * 40, "UPPER"):
        assert safe_outcome(bad) == "error"


# ---------- repository ----------
def test_stats_counts_rates_and_days():
    repo = MemoryRepo()
    repo.record_turn(turn("c1", "answered", latency_ms=2000))
    repo.record_turn(turn("c1", "answered", cached=True, latency_ms=5))
    repo.record_turn(turn("c2", "no_info", question="what is the moon", latency_ms=1000, has_image=True))
    repo.record_turn(turn("c3", "smalltalk", question="hi", latency_ms=1))
    repo.record_turn(turn("old", "answered", ts=NOW - timedelta(days=30)))

    stats = repo.stats(since_days(7, NOW), 7)
    assert stats["turns"] == 4 and stats["conversations"] == 3
    assert stats["outcomes"] == {"answered": 2, "no_info": 1, "smalltalk": 1}
    assert stats["answer_rate"] == pytest.approx(2 / 3, abs=1e-3)  # greetings are not counted
    assert stats["cache_rate"] == 0.25
    assert stats["image_turns"] == 1
    assert stats["avg_latency_ms"] == round((2000 + 1000 + 1) / 3)  # cached turns excluded
    assert len(stats["per_day"]) == 7
    assert stats["per_day"][-1] == {"date": "2026-11-03", "turns": 4, "no_info": 1}


def test_stats_with_no_data():
    stats = MemoryRepo().stats(since_days(7, NOW), 7)
    assert stats["turns"] == 0 and stats["answer_rate"] is None and stats["avg_latency_ms"] is None


def test_conversation_list_filters_search_and_detail():
    repo = MemoryRepo()
    repo.record_turn(turn("c1", "answered", ts=NOW - timedelta(minutes=5), question="how to hide age"))
    repo.record_turn(turn("c1", "no_info", ts=NOW - timedelta(minutes=4), question="and the moon?"))
    repo.record_turn(turn("c2", "answered", ts=NOW, question="change photo"))

    listing = repo.list_conversations(0, 10, None, None)
    assert [c["conv_id"] for c in listing["items"]] == ["c2", "c1"]  # newest first
    assert listing["items"][1]["turns"] == 2 and listing["items"][1]["first_question"] == "how to hide age"

    assert [c["conv_id"] for c in repo.list_conversations(0, 10, "no_info", None)["items"]] == ["c1"]
    assert [c["conv_id"] for c in repo.list_conversations(0, 10, None, "MOON")["items"]] == ["c1"]
    assert repo.list_conversations(1, 1, None, None)["items"][0]["conv_id"] == "c1"
    assert repo.list_conversations(0, 10, None, "nothing like this")["total"] == 0

    detail = repo.get_conversation("c1")
    assert [t["question"] for t in detail["turns"]] == ["how to hide age", "and the moon?"]
    assert repo.get_conversation("missing") is None


def test_unanswered_groups_repeats():
    repo = MemoryRepo()
    for minutes in range(3):
        repo.record_turn(
            turn("c", "no_info", question="Is it in Spain?", ts=NOW - timedelta(minutes=minutes))
        )
    repo.record_turn(turn("d", "no_info", question="is IT in   spain?", ts=NOW, top_score=0.2))
    repo.record_turn(turn("e", "no_info", question="other", ts=NOW))
    repo.record_turn(turn("f", "answered", question="fine", ts=NOW))
    result = repo.unanswered(since_days(7, NOW), 0, 10)
    rows = result["items"]
    assert result["total"] == 2
    assert [(r["count"], r["question"]) for r in rows] == [(4, "is IT in   spain?"), (1, "other")]
    assert rows[0]["avg_top_score"] == pytest.approx((0.6 * 3 + 0.2) / 4, abs=1e-3)

    first_page = repo.unanswered(since_days(7, NOW), 0, 1)
    assert first_page["total"] == 2 and first_page["items"][0]["count"] == 4
    second_page = repo.unanswered(since_days(7, NOW), 1, 1)
    assert second_page["total"] == 2 and second_page["items"][0]["question"] == "other"
    assert repo.unanswered(since_days(7, NOW), 5, 5) == {"total": 2, "items": []}


def test_memory_cap_drops_oldest_and_their_conversations():
    repo = MemoryRepo(max_turns=3)
    for i in range(5):
        repo.record_turn(turn(f"c{i}", ts=NOW + timedelta(seconds=i), question=f"q{i}"))
    ids = [c["conv_id"] for c in repo.list_conversations(0, 10, None, None)["items"]]
    assert ids == ["c4", "c3", "c2"]


def test_documents_lifecycle():
    repo = MemoryRepo()
    base = {"id": "d1", "filename": "a.pdf", "title": "A", "status": "queued", "uploaded_at": NOW}
    repo.create_document(base)
    repo.create_document({**base, "id": "d2", "status": "done", "uploaded_at": NOW + timedelta(hours=1)})
    assert [d["id"] for d in repo.list_documents()] == ["d2", "d1"]

    repo.update_document("d1", status="processing")
    assert repo.get_document("d1")["status"] == "processing"
    assert repo.fail_unfinished_documents("restart") == 1
    assert repo.get_document("d1")["status"] == "failed" and repo.get_document("d1")["error"] == "restart"
    assert repo.get_document("d2")["status"] == "done"

    assert repo.delete_document("d1") and not repo.delete_document("d1")
    repo.update_document("nope", status="done")  # unknown ids are ignored


# ---------- recorder ----------
def test_recorder_conversation_ids_and_reset():
    repo, kv = MemoryRepo(), MemoryKV()
    rec = TurnRecorder(repo, kv)
    first = rec.conversation_id("sess")
    assert rec.conversation_id("sess") == first and rec.conversation_id("other") != first
    rec.forget("sess")
    assert rec.conversation_id("sess") != first


def test_recorder_masks_and_hashes_session():
    repo = MemoryRepo()
    rec = TurnRecorder(repo, MemoryKV())
    rec.record(
        conv_id="c",
        session_id="secret-session-id",
        question="my email is a@b.com",
        answer="ok, call 9876543210",
        outcome="answered",
        top_score=0.5,
        sources=[{"type": "website", "title": "T", "url": "https://x.io", "page": None, "extra": "dropped"}],
        video_id="v",
        cached=False,
        has_image=False,
        latency_ms=12,
    )
    saved = repo.get_conversation("c")["turns"][0]
    assert saved["question"] == "my email is [email]" and "[number]" in saved["answer"]
    assert "secret-session-id" not in str(saved) and len(saved["session"]) == 10
    assert "extra" not in saved["sources"][0]


def test_recorder_never_raises():
    class Broken(MemoryRepo):
        def record_turn(self, turn):
            raise RuntimeError("mongo is down")

    TurnRecorder(Broken(), MemoryKV()).record(
        conv_id="c", session_id="s", question="q", answer="a", outcome="answered", top_score=0.1,
        sources=[], video_id=None, cached=False, has_image=False, latency_ms=1,
    )  # fmt: skip
