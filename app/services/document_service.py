import hashlib
import logging
import re
from sqlalchemy.orm import Session
from app.config.settings import settings
from app.db.repositories.document_repository import DocumentRepository
from app.models.document import Document
from app.models.rag_schemas import DocType
from app.rag.extract import extract_text
from app.rag.ingest import IngestionPipeline
from app.rag.vector_store import VectorStore
from app.services.audit_service import AuditService
from app.utils.errors import BusinessRuleError, NotFoundError, PayloadTooLargeError

logger = logging.getLogger(__name__)

def slugify(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")

class DocumentService:
    def __init__(self, db: Session, pipeline: IngestionPipeline, store: VectorStore):
        self.db = db
        self.pipeline = pipeline
        self.store = store
        self.repo = DocumentRepository(db)

    def upload(self, filename: str, data: bytes, title: str, doc_type: DocType, user: str) -> Document:
        if len(data) > settings.max_upload_mb * 1024 * 1024:
            raise PayloadTooLargeError(f"File exceeds {settings.max_upload_mb} MB")
        slug = slugify(title)
        if not slug:
            raise BusinessRuleError("Title must contain letters or numbers")

        text = extract_text(filename, data)
        doc_id = f"{doc_type.value}__{slug}"
        chunk_count = self.pipeline.ingest(doc_id, title, doc_type.value, text, filename)

        sha = hashlib.sha256(data).hexdigest()
        doc = self.repo.get_by_doc_id(doc_id)
        if doc:   # same title and type: this is a new version, replace it
            doc.filename, doc.content_sha256 = filename, sha
            doc.chunk_count, doc.uploaded_by = chunk_count, user
        else:
            doc = self.repo.add(Document(
                doc_id=doc_id, title=title, doc_type=doc_type.value, filename=filename,
                content_sha256=sha, chunk_count=chunk_count, uploaded_by=user,
            ))
        AuditService.record(
            self.db,
            "document.uploaded",
            "document",
            doc_id,
            actor=user,
            details={"sha256": sha},
        )
        self.db.commit()
        logger.info("document uploaded doc_id=%s chunks=%d by=%s sha=%s", doc_id, chunk_count, user, sha[:12])
        return doc

    def list(self, limit: int, offset: int) -> list[Document]:
        return self.repo.list(limit, offset)

    def delete(self, doc_id: str, user: str = "system") -> None:
        doc = self.repo.get_by_doc_id(doc_id)
        if not doc:
            raise NotFoundError(f"Document {doc_id} not found")
        self.store.delete_document(doc_id)
        self.db.delete(doc)
        AuditService.record(
            self.db,
            "document.deleted",
            "document",
            doc_id,
            actor=user,
        )
        self.db.commit()
        logger.info("document deleted doc_id=%s", doc_id)