import re

import pytest

from app.ingestion.chunking import chunk_text, clean_text

SENTENCE = "HelloQ lets you manage privacy settings from the profile page. "


def test_clean_text_keeps_paragraphs():
    assert clean_text("a  b\t c\r\n\r\n\r\n\r\nd e") == "a b c\n\nd e"


def test_short_text_is_one_chunk_and_tiny_text_is_dropped():
    text = SENTENCE * 3
    assert chunk_text(text) == [clean_text(text)]
    assert chunk_text("Home | About") == []


def test_chunks_respect_size_and_cover_everything():
    paragraphs = [f"Paragraph {i}. " + SENTENCE * 6 for i in range(12)]
    text = "\n\n".join(paragraphs)
    chunks = chunk_text(text, max_chars=500, overlap=100)
    assert len(chunks) > 3
    assert all(len(c) <= 500 for c in chunks)
    joined = " ".join(chunks)
    for i in range(12):
        assert f"Paragraph {i}." in joined


def test_chunks_overlap_and_start_on_word_boundaries():
    text = " ".join(f"Sentence number {i} explains one thing clearly." for i in range(60))
    chunks = chunk_text(text, max_chars=300, overlap=80)
    assert len(chunks) > 2
    for previous, current in zip(chunks, chunks[1:], strict=False):
        head = current.split("\n")[0].split(" ")[0]
        assert head and head in previous  # the next chunk re-uses the end of the last
    for chunk in chunks:
        assert not re.match(r"^[a-z]*\d?[a-z]+ ", chunk) or chunk.split()[0] in text.split()


def test_huge_token_is_split():
    chunks = chunk_text("x" * 2500, max_chars=1000, overlap=100)
    assert all(len(c) <= 1000 for c in chunks)
    assert sum(len(c) for c in chunks) >= 2500


def test_is_deterministic_and_validates_arguments():
    text = SENTENCE * 40
    assert chunk_text(text) == chunk_text(text)
    with pytest.raises(ValueError):
        chunk_text(text, max_chars=100, overlap=100)
