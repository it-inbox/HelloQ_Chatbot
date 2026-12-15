import sys
import types

import pytest

from app.services.vector_store import (
    EMBEDDING_FIELD,
    MongoVectorStore,
    VectorItem,
    atlas_score_to_cosine,
    id_prefix,
)


class FakeCollection:
    def __init__(self, name="kb_chunks"):
        self.name = name
        self.search_indexes = []
        self.created_models = []
        self.pipelines = []
        self.results = []
        self.bulk = []
        self.deletes = []

    def list_search_indexes(self, name=None):
        return iter([i for i in self.search_indexes if name is None or i["name"] == name])

    def create_search_index(self, model):
        self.created_models.append(model)

    def bulk_write(self, ops, ordered=True):
        self.bulk.append(list(ops))

    def delete_many(self, query):
        self.deletes.append(query)
        return types.SimpleNamespace(deleted_count=3)

    def estimated_document_count(self):
        return 7

    def aggregate(self, pipeline, **kwargs):
        self.pipelines.append(pipeline)
        self.agg_kwargs = kwargs
        return iter(self.results)


class FakeDb(dict):
    def __init__(self, coll):
        super().__init__()
        self.coll = coll
        self.created = []

    def __getitem__(self, name):
        return self.coll

    def list_collection_names(self):
        return [] if self.created == [] and not getattr(self, "exists", False) else [self.coll.name]

    def create_collection(self, name):
        self.created.append(name)


class FakeClient:
    def __init__(self, coll):
        self.db = FakeDb(coll)
        self.admin = types.SimpleNamespace(command=lambda *_: {"ok": 1})

    def __getitem__(self, name):
        return self.db


@pytest.fixture
def fake_pymongo(monkeypatch):
    """The real pymongo is not needed: ReplaceOne and SearchIndexModel are simple records."""
    module = types.ModuleType("pymongo")
    module.ReplaceOne = lambda flt, doc, upsert=False: ("replace", flt, doc, upsert)
    operations = types.ModuleType("pymongo.operations")
    operations.SearchIndexModel = lambda **kw: types.SimpleNamespace(**kw)
    module.operations = operations
    monkeypatch.setitem(sys.modules, "pymongo", module)
    monkeypatch.setitem(sys.modules, "pymongo.operations", operations)


def make_store(create=True, dimension=384):
    coll = FakeCollection()
    client = FakeClient(coll)
    store = MongoVectorStore(
        uri="unused", db_name="helloq", collection="kb_chunks", index_name="idx",
        dimension=dimension, num_candidates=150, create_if_missing=create, client=client,
    )  # fmt: skip
    return store, coll, client


def test_score_conversion():
    assert atlas_score_to_cosine(1.0) == 1.0
    assert atlas_score_to_cosine(0.5) == 0.0  # Atlas' "unrelated"
    assert atlas_score_to_cosine(0.71) == pytest.approx(0.42)  # the evidence threshold
    assert atlas_score_to_cosine(0.2) == 0.0  # never negative


def test_connect_creates_missing_collection_and_index(fake_pymongo):
    store, coll, client = make_store()
    store.connect()
    assert client.db.created == ["kb_chunks"]
    model = coll.created_models[0]
    assert model.name == "idx" and model.type == "vectorSearch"
    field = model.definition["fields"][0]
    assert field == {"type": "vector", "path": EMBEDDING_FIELD, "numDimensions": 384, "similarity": "cosine"}
    store.connect()  # second call does nothing
    assert len(coll.created_models) == 1


def test_connect_refuses_to_create_when_disabled():
    store, _, _ = make_store(create=False)
    with pytest.raises(RuntimeError, match="does not exist"):
        store.connect()


def test_connect_checks_dimension_of_existing_index():
    store, coll, client = make_store(dimension=384)
    client.db.exists = True
    coll.search_indexes = [
        {
            "name": "idx",
            "latestDefinition": {"fields": [{"type": "vector", "path": "embedding", "numDimensions": 768}]},
        }
    ]
    with pytest.raises(RuntimeError, match="768"):
        store.connect()

    ok, coll2, client2 = make_store(dimension=384)
    client2.db.exists = True
    coll2.search_indexes = [
        {
            "name": "idx",
            "queryable": True,
            "latestDefinition": {"fields": [{"type": "vector", "path": "embedding", "numDimensions": 384}]},
        }
    ]
    ok.connect()
    assert coll2.created_models == []


def connected(store, client):
    client.db.exists = True
    store._connected = True  # skip connect(): covered above
    return store


def test_query_builds_pipeline_converts_scores_and_filters():
    store, coll, client = make_store()
    connected(store, client)
    coll.results = [
        {
            "_id": "a",
            "text": "Go to Settings.",
            "source": "website",
            "url": "https://x.io/a",
            "title": "A",
            "score": 0.95,
        },
        {"_id": "b", "text": "Weak match", "source": "document", "file": "g.pdf", "page": 4.0, "score": 0.7},
        {"_id": "c", "text": "Unrelated", "source": "website", "score": 0.5},
    ]
    passages = store.query([0.1] * 384, top_k=5, min_score=0.30)

    stage = coll.pipelines[0][0]["$vectorSearch"]
    assert stage["index"] == "idx" and stage["path"] == "embedding" and stage["limit"] == 5
    assert stage["numCandidates"] >= 150 and len(stage["queryVector"]) == 384
    assert {"$unset": "embedding"} in coll.pipelines[0]

    assert [p.title for p in passages] == ["A", "g.pdf"]  # "Unrelated" (cosine 0) is filtered out
    assert passages[0].score == pytest.approx(0.9)
    assert passages[1].source == "document" and passages[1].page == 4
    assert passages[0].url == "https://x.io/a"


def test_upsert_batches_and_keeps_ids(fake_pymongo):
    store, coll, client = make_store()
    connected(store, client)
    items = [VectorItem(f"id-{i}", [0.1, 0.2], {"text": f"t{i}", "source": "website"}) for i in range(5)]
    assert store.upsert(items, batch_size=2) == 5
    assert [len(b) for b in coll.bulk] == [2, 2, 1]
    kind, flt, doc, upsert = coll.bulk[0][0]
    assert kind == "replace" and flt == {"_id": "id-0"} and upsert is True
    assert doc["_id"] == "id-0" and doc["embedding"] == [0.1, 0.2] and doc["text"] == "t0"


def test_deletes_are_scoped_and_escaped():
    store, coll, client = make_store()
    connected(store, client)
    assert store.delete_ids([]) == 0 and coll.deletes == []
    assert store.delete_ids(["a", "b"]) == 3
    assert coll.deletes[0] == {"_id": {"$in": ["a", "b"]}}

    store.delete_stale("web-3fa.-", {"web-3fa.-0000"})
    query = coll.deletes[1]["_id"]
    assert query["$regex"] == r"^web\-3fa\.\-" and query["$nin"] == ["web-3fa.-0000"]
    store.delete_stale("doc-1-", set())  # delete everything for a document
    assert "$nin" not in coll.deletes[2]["_id"]
    assert store.count() == 7


def test_id_prefix_only_for_our_ids():
    assert id_prefix("web-3fa91c0b22de-0007") == "web-3fa91c0b22de-"
    assert id_prefix("doc-3fa91c0b22de-0123") == "doc-3fa91c0b22de-"
    assert id_prefix("legacy-id-1") is None and id_prefix("") is None


def test_list_sources_groups_chunks_per_page_or_file():
    store, coll, client = make_store()
    connected(store, client)
    coll.results = [
        {"_id": {"source": "website", "url": "https://x.io/a"}, "chunks": 5, "title": "A",
         "sample_id": "web-3fa91c0b22de-0000", "ingested_at": "2026-11-04T08:00:00+00:00"},
        {"_id": {"source": "document", "file": "g.pdf", "doc_id": "d1"}, "chunks": 9, "title": "G",
         "pages": 3, "sample_id": "doc-aaaaaaaaaaaa-0000"},
        {"_id": {"source": "website", "url": "https://old.io"}, "chunks": 2, "sample_id": "legacy-1"},
    ]  # fmt: skip
    rows = store.list_sources()
    group = coll.pipelines[-1][0]["$group"]
    assert group["chunks"] == {"$sum": 1} and group["_id"]["url"] == "$url"
    assert coll.agg_kwargs == {"allowDiskUse": True}
    assert rows[0]["prefix"] == "web-3fa91c0b22de-" and rows[0]["chunks"] == 5
    assert rows[1]["doc_id"] == "d1" and rows[1]["pages"] == 3
    assert rows[2]["prefix"] is None and rows[2]["title"] is None
