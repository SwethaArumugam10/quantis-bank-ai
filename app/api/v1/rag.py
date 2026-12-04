from fastapi import APIRouter, Depends
from app.api.deps import get_answerer, get_current_user, get_retriever
from app.models.rag_schemas import AskRequest, AskResponse, SearchHitRead, SearchRequest
from app.models.user import User
from app.rag.answerer import GroundedAnswerer
from app.rag.retriever import Retriever

router = APIRouter(prefix="/api/v1/rag", tags=["rag"])

@router.post("/search", response_model=list[SearchHitRead], dependencies=[Depends(get_current_user)])
def search(body: SearchRequest, retriever: Retriever = Depends(get_retriever)):
    hits = retriever.retrieve(body.query, k=body.k, doc_type=body.doc_type.value if body.doc_type else None)
    return [
        SearchHitRead(
            chunk_id=h.chunk_id, doc_id=h.metadata.get("doc_id", ""), title=h.metadata.get("title", ""),
            doc_type=h.metadata.get("doc_type", ""), chunk_index=h.metadata.get("chunk_index", 0),
            score=h.score, text=h.text,
        )
        for h in hits
    ]

@router.post("/ask", response_model=AskResponse)
def ask(
    body: AskRequest,
    answerer: GroundedAnswerer = Depends(get_answerer),
    user: User = Depends(get_current_user),
):
    return answerer.ask(body.question, body.doc_type.value if body.doc_type else None, user.username)