import base64
import io
import json
import wave

import pytest

from app.ingestion.pipeline import Chunk, index_chunks, stable_prefix
from app.services.audio import concat_wavs, split_for_tts, strip_markdown
from app.services.images import ImageError, validate_data_url
from app.services.videos import VideoRecommender, load_catalog, youtube_id

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 32
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"0" * 20


def data_url(raw: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(raw).decode()}"


# ---------- images ----------
def test_valid_images_pass():
    assert validate_data_url(data_url(PNG, "image/png")) == ("image/png", len(PNG))
    assert validate_data_url(data_url(JPEG, "image/jpeg"))[0] == "image/jpeg"
    assert validate_data_url(data_url(WEBP, "image/webp"))[0] == "image/webp"


@pytest.mark.parametrize(
    "bad",
    [
        "not a data url",
        "data:image/gif;base64,R0lGODlh",
        "data:image/png;base64,!!!notbase64!!!",
        data_url(b"<script>alert(1)</script>", "image/png"),  # wrong content for the label
        data_url(PNG, "image/jpeg"),  # label does not match content
        "data:image/png;base64," + "A" * 7_000_000,  # too large
    ],
)
def test_bad_images_are_rejected(bad):
    with pytest.raises(ImageError):
        validate_data_url(bad)


# ---------- audio ----------
def make_wav(frames: int, rate: int = 24000) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x01\x00" * frames)
    return out.getvalue()


def test_concat_wavs_joins_audio():
    joined = concat_wavs([make_wav(100), make_wav(250), make_wav(50)])
    with wave.open(io.BytesIO(joined), "rb") as w:
        assert (w.getnframes(), w.getframerate(), w.getnchannels()) == (400, 24000, 1)
    single = make_wav(10)
    assert concat_wavs([single]) is single
    with pytest.raises(ValueError):
        concat_wavs([make_wav(10, 24000), make_wav(10, 16000)])


def test_split_for_tts_and_markdown_stripping():
    text = strip_markdown(
        "# Title\n**Bold** step one. See [guide](https://x.io/a) and https://x.io/b\n- item"
    )
    assert "*" not in text and "#" not in text and "x.io" not in text and "guide" in text
    chunks = split_for_tts("One sentence here. " * 40, limit=200, max_chunks=3)
    assert 1 <= len(chunks) <= 3 and all(len(c) <= 200 for c in chunks)
    assert all(len(c) <= 50 for c in split_for_tts("word " * 100, limit=50, max_chunks=99))
    assert split_for_tts("   ") == []


# ---------- videos ----------
def test_youtube_id_validation():
    assert youtube_id("https://youtu.be/3qPbNs_jVpA") == "3qPbNs_jVpA"
    assert youtube_id("https://www.youtube.com/watch?v=3qPbNs_jVpA") == "3qPbNs_jVpA"
    assert youtube_id("http://youtu.be/3qPbNs_jVpA") is None
    assert youtube_id("https://evil.com/watch?v=3qPbNs_jVpA") is None
    assert youtube_id("https://youtu.be/short") is None


def test_catalog_loads_and_matches_whole_words():
    videos = load_catalog()
    assert len(videos) == 4
    rec = VideoRecommender(videos)  # keyword matching needs no embeddings
    assert rec.recommend("How can I hide my online status?")["id"] == "profile_settings"
    assert rec.recommend("How do I create account?")["id"] == "profile_setup"
    assert rec.recommend("Tell me about my attachment style")["id"] == "mirror_ai"
    assert rec.recommend("what is a chatbot?") is None  # "chat" must not match inside "chatbot"
    assert rec.recommend("") is None


def _axis_embed(question_axis, answer_axis=None, calls=None):
    """Videos get one axis each; the question (and the answer) point at the chosen axes.

    The recommender embeds the four video texts once, then the question (and the answer, in the same
    call) for every request.
    """

    def unit(axis):
        vector = [0.0] * 4
        if axis is not None:
            vector[axis] = 1.0
        return vector

    def embed(texts):
        if calls is not None:
            calls.append(len(texts))
        if len(texts) == 4:  # the video catalogue
            return [unit(i) for i in range(4)]
        out = [unit(question_axis)]
        if len(texts) == 2:
            out.append(unit(question_axis if answer_axis is None else answer_axis))
        return out

    return embed


def test_semantic_fallback_uses_cached_video_embeddings():
    calls = []
    rec = VideoRecommender(load_catalog(), embed=_axis_embed(2, calls=calls))
    assert rec.recommend("zzz unmatched words")["id"] == "profile_settings"
    assert rec.recommend("qqq other unmatched words")["id"] == "profile_settings"
    assert calls.count(4) == 1  # the four video texts were embedded only once


def test_no_video_when_the_question_is_only_loosely_related():
    def embed(texts):
        if len(texts) > 1:
            return [[1.0 if i == j else 0.0 for j in range(4)] for i in range(len(texts))]
        return [[0.4, 0.4, 0.4, 0.4]]  # 0.4 to every video: below the 0.55 bar

    assert VideoRecommender(load_catalog(), embed=embed).recommend("zzz unmatched") is None


def test_a_keyword_alone_is_not_enough_when_the_meaning_does_not_match():
    # "chat" matches the chat video by keyword, but the question is really about axis 2
    rec = VideoRecommender(load_catalog(), embed=_axis_embed(None))  # similarity 0 to everything
    assert rec.recommend("is the chat safe for kids") is None


def test_keyword_plus_some_similarity_is_enough():
    def embed(texts):
        if len(texts) > 1:
            return [[1.0 if i == j else 0.0 for j in range(4)] for i in range(len(texts))]
        return [[0.4, 0.4, 0.4, 0.4]]  # 0.4: above the keyword bar (0.35), below the free bar (0.55)

    rec = VideoRecommender(load_catalog(), embed=embed)
    assert rec.recommend("How can I hide my online status?")["id"] == "profile_settings"


def test_video_is_dropped_when_the_answer_is_about_something_else():
    ids = [v.id for v in load_catalog()]
    # the question points at video 2, the answer at video 3
    rec = VideoRecommender(load_catalog(), embed=_axis_embed(2, answer_axis=3))
    assert rec.recommend("zzz question", "an answer about another topic") is None
    ok = VideoRecommender(load_catalog(), embed=_axis_embed(2, answer_axis=2))
    assert ok.recommend("zzz question", "an answer on the same topic")["id"] == ids[2]


# ---------- indexing pipeline ----------
class RecordingStore:
    def __init__(self):
        self.items = []
        self.kept = None

    def upsert(self, items, batch_size=50):
        self.items = list(items)
        return len(self.items)

    def delete_stale(self, prefix, keep_ids):
        self.kept = (prefix, keep_ids)
        return 2


class CountingEmbedder:
    def __init__(self):
        self.batches = []

    def embed(self, texts):
        self.batches.append(len(texts))
        return [[0.1, 0.2]] * len(texts)


def test_index_chunks_uses_stable_ids_and_removes_stale():
    embedder, store = CountingEmbedder(), RecordingStore()
    chunks = [Chunk(f"t{i}", {"text": f"t{i}"}) for i in range(70)]
    prefix = stable_prefix("web", "https://thehelloq.com/a")
    result = index_chunks(embedder, store, prefix, chunks)

    assert embedder.batches == [64, 6]
    assert (result.upserted, result.deleted) == (70, 2)
    assert store.items[0].id == f"{prefix}0000" and store.items[-1].id == f"{prefix}0069"
    assert store.kept[0] == prefix and len(store.kept[1]) == 70
    assert prefix == stable_prefix("web", "https://thehelloq.com/a") != stable_prefix("web", "x")


def test_catalog_file_is_valid_json():
    from app.services.videos import DEFAULT_CATALOG

    assert all("keywords" in v for v in json.loads(DEFAULT_CATALOG.read_text(encoding="utf-8")))


def test_fallback_chat_uses_backup_when_main_fails_or_is_empty():
    from app.services.llm import FallbackChat

    class Boom:
        def complete(self, system, messages):
            raise RuntimeError("down")

    class Empty:
        def complete(self, system, messages):
            return "  "

    class Ok:
        def __init__(self, text):
            self.text = text
            self.calls = 0

        def complete(self, system, messages):
            self.calls += 1
            return self.text

    backup = Ok("from groq")
    assert FallbackChat(Boom(), backup).complete("s", []) == "from groq"
    assert FallbackChat(Empty(), backup).complete("s", []) == "from groq"
    main, spare = Ok("from openai"), Ok("from groq")
    assert FallbackChat(main, spare).complete("s", []) == "from openai"
    assert spare.calls == 0


def test_openai_chat_parses_reply_and_sends_key():
    import pytest

    httpx = pytest.importorskip("httpx")

    from app.services.llm import OpenAIChat

    seen = {}

    def handler(request):
        seen["auth"] = request.headers["authorization"]
        seen["body"] = request.read().decode()
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "hi"}, "finish_reason": "stop"}]}
        )

    chat = OpenAIChat("test-key", "m")
    chat._http = httpx.Client(transport=httpx.MockTransport(handler))
    assert chat.complete("sys", [{"role": "user", "content": "q"}]) == "hi"
    assert seen["auth"] == "Bearer test-key" and '"max_completion_tokens"' in seen["body"]


def test_video_catalog_skips_entries_without_a_link():
    from app.services.videos import load_catalog

    videos = load_catalog()
    assert all(v.video_id for v in videos)
    import json

    from app.services.videos import DEFAULT_CATALOG

    assert len(json.loads(DEFAULT_CATALOG.read_text())) == 8
