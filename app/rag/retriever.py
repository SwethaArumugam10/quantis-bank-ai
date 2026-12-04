import logging
from app.config.settings import settings
from app.rag.embedder import TitanEmbedder
from app.rag.vector_store import SearchHit, VectorStore

logger = logging.getLogger(__name__)

class Retriever:
    def __init__(self, embedder: TitanEmbedder, store: VectorStore, min_score: float | None = None):
        self.embedder = embedder
        self.store = store
        self.min_score = settings.retrieval_min_score if min_score is None else min_score

    def retrieve(self, query: str, k: int = 5, doc_type: str | None = None) -> list[SearchHit]:
        vector = self.embedder.embed_text(query)
        filters = {"doc_type": doc_type} if doc_type else None
        hits = self.store.search(vector, k, filters)
        kept = [h for h in hits if h.score >= self.min_score]
        logger.info("retrieve k=%d type=%s returned=%d kept=%d", k, doc_type, len(hits), len(kept))
        return kept