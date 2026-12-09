import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from opensearchpy import OpenSearch, OpenSearchException, helpers
from app.config.settings import settings
from app.utils.errors import ExternalServiceError
import boto3
from opensearchpy import (
    AWSV4SignerAuth, OpenSearch, OpenSearchException, RequestsHttpConnection, helpers,
)

logger = logging.getLogger(__name__)

@dataclass
class IndexedChunk:
    chunk_id: str
    text: str
    embedding: list[float]
    metadata: dict = field(default_factory=dict)

@dataclass
class SearchHit:
    chunk_id: str
    text: str
    score: float
    metadata: dict = field(default_factory=dict)

class VectorStore(ABC):
    @abstractmethod
    def ensure_index(self) -> None: ...
    @abstractmethod
    def add_chunks(self, chunks: list[IndexedChunk]) -> int: ...
    @abstractmethod
    def search(self, vector: list[float], k: int, filters: dict | None = None) -> list[SearchHit]: ...
    @abstractmethod
    def delete_document(self, doc_id: str) -> int: ...

def _index_body() -> dict:
    return {
        "settings": {"index": {"knn": True}},
        "mappings": {
            "properties": {
                "embedding": {
                    "type": "knn_vector",
                    "dimension": settings.embedding_dimensions,
                    "method": {
                        "name": "hnsw",
                        "space_type": "cosinesimil",
                        "engine": "lucene",
                        "parameters": {"ef_construction": 128, "m": 16},
                    },
                },
                "text": {"type": "text"},
                "doc_id": {"type": "keyword"},
                "title": {"type": "keyword"},
                "doc_type": {"type": "keyword"},
                "source": {"type": "keyword"},
                "chunk_index": {"type": "integer"},
            }
        },
    }

class OpenSearchVectorStore(VectorStore):
    # def __init__(self, client: OpenSearch | None = None, index: str | None = None):
    #   self.client = client or make_opensearch_client(
    #         hosts=[settings.opensearch_url], timeout=30, max_retries=3, retry_on_timeout=True
    #     )

    def __init__(self, client: OpenSearch | None = None, index: str | None = None):
        self.index = index or settings.opensearch_index
        self.client = client or make_opensearch_client()

    def ensure_index(self) -> None:
        try:
            if not self.client.indices.exists(index=self.index):
                self.client.indices.create(index=self.index, body=_index_body())
                logger.info("created index %s", self.index)
        except OpenSearchException as exc:
            raise ExternalServiceError("Vector store unavailable") from exc

    def add_chunks(self, chunks: list[IndexedChunk]) -> int:
        actions = [
            {
                "_index": self.index,
                "_id": c.chunk_id,
                "_source": {"text": c.text, "embedding": c.embedding, **c.metadata},
            }
            for c in chunks
        ]
        try:
            ok, _ = helpers.bulk(self.client, actions, refresh=True)
        except OpenSearchException as exc:
            logger.error("bulk index failed: %s", exc)
            raise ExternalServiceError("Vector store write failed") from exc
        return ok

    def search(self, vector, k, filters=None) -> list[SearchHit]:
        knn: dict = {"vector": vector, "k": k}
        if filters:
            knn["filter"] = {"bool": {"filter": [{"term": {f: v}} for f, v in filters.items()]}}
        body = {
            "size": k,
            "query": {"knn": {"embedding": knn}},
            "_source": {"excludes": ["embedding"]},
        }
        try:
            resp = self.client.search(index=self.index, body=body)
        except OpenSearchException as exc:
            logger.error("search failed: %s", exc)
            raise ExternalServiceError("Vector store search failed") from exc
        hits = []
        for h in resp["hits"]["hits"]:
            src = dict(h["_source"])
            hits.append(SearchHit(h["_id"], src.pop("text"), h["_score"], src))
        return hits

    def delete_document(self, doc_id: str) -> int:
        try:
            resp = self.client.delete_by_query(
                index=self.index,
                body={"query": {"term": {"doc_id": doc_id}}},
                refresh=True,
                ignore=[404],
            )
        except OpenSearchException as exc:
            raise ExternalServiceError("Vector store delete failed") from exc
        return resp.get("deleted", 0)

def make_opensearch_client() -> OpenSearch:
    common = dict(hosts=[settings.opensearch_url], timeout=30, max_retries=3, retry_on_timeout=True)
    if settings.opensearch_auth == "sigv4":
        session = boto3.Session(profile_name=settings.aws_profile or None,
                                region_name=settings.aws_region)
        auth = AWSV4SignerAuth(session.get_credentials(), settings.aws_region, "es")
        return OpenSearch(**common, http_auth=auth, use_ssl=True, verify_certs=True,
                          connection_class=RequestsHttpConnection)
    return OpenSearch(**common)