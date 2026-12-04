from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.document import Document

class DocumentRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_doc_id(self, doc_id: str) -> Document | None:
        return self.db.scalar(select(Document).where(Document.doc_id == doc_id))

    def add(self, doc: Document) -> Document:
        self.db.add(doc)
        self.db.flush()
        return doc

    def list(self, limit: int, offset: int) -> list[Document]:
        stmt = select(Document).order_by(Document.created_at.desc()).limit(limit).offset(offset)
        return list(self.db.scalars(stmt))