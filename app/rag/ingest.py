import logging
from app.rag.chunker import chunk_text
from app.rag.embedder import TitanEmbedder
from app.rag.vector_store import IndexedChunk, VectorStore
from app.utils.errors import BusinessRuleError

logger = logging.getLogger(__name__)

class IngestionPipeline:
    def __init__(self, embedder: TitanEmbedder, store: VectorStore):
        self.embedder = embedder
        self.store = store

    def ingest(self, doc_id: str, title: str, doc_type: str, text: str, source: str = "") -> int:
        pieces = chunk_text(text)
        if not pieces:
            raise BusinessRuleError("Document contains no extractable text")

        # Embed BEFORE touching the index, so a Bedrock failure can't wipe the old version.
        vectors = self.embedder.embed_many(pieces)

        self.store.delete_document(doc_id)   # re-ingesting replaces, never duplicates
        chunks = [
            IndexedChunk(
                chunk_id=f"{doc_id}:{i}",
                text=piece,
                embedding=vec,
                metadata={
                    "doc_id": doc_id, "title": title, "doc_type": doc_type,
                    "source": source, "chunk_index": i,
                },
            )
            for i, (piece, vec) in enumerate(zip(pieces, vectors))
        ]
        count = self.store.add_chunks(chunks)
        logger.info("ingested doc_id=%s type=%s chunks=%d", doc_id, doc_type, count)
        return count