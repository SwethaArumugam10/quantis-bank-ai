from datetime import datetime
from enum import Enum
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field

class DocType(str, Enum):
    FX_POLICY = "fx_policy"
    FI_POLICY = "fi_policy"
    SETTLEMENT_PROCEDURE = "settlement_procedure"
    TRADE_DOCUMENT = "trade_document"

class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    doc_id: str
    title: str
    doc_type: str
    filename: str
    chunk_count: int
    uploaded_by: str
    created_at: datetime
    updated_at: datetime

class SearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=500)
    k: int = Field(default=5, ge=1, le=20)
    doc_type: DocType | None = None

class SearchHitRead(BaseModel):
    chunk_id: str
    doc_id: str
    title: str
    doc_type: str
    chunk_index: int
    score: float
    text: str

class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    doc_type: DocType | None = None

class Citation(BaseModel):
    n: int
    doc_id: str
    title: str
    chunk_index: int
    score: float
    snippet: str

class AskResponse(BaseModel):
    answer: str
    grounded: bool
    citations: list[Citation]
    usage: dict = {}