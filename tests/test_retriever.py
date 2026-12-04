from app.rag.retriever import Retriever
from app.rag.vector_store import SearchHit


class FakeEmbedder:
    def embed_text(self, text):
        return [1.0, 0.0]


class FakeStore:
    def __init__(self):
        self.last_filters = None

    def search(self, vector, k, filters=None):
        self.last_filters = filters
        return [
            SearchHit("a:0", "relevant", 0.9, {}),
            SearchHit("b:0", "noise", 0.3, {}),
        ]


def test_min_score_drops_weak_hits():
    retriever = Retriever(FakeEmbedder(), FakeStore(), min_score=0.5)

    hits = retriever.retrieve("anything")

    assert [hit.chunk_id for hit in hits] == ["a:0"]


def test_doc_type_becomes_filter():
    store = FakeStore()
    retriever = Retriever(FakeEmbedder(), store)

    retriever.retrieve("query", doc_type="fx_policy")

    assert store.last_filters == {"doc_type": "fx_policy"}
