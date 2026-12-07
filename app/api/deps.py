import jwt
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from app.db.repositories.user_repository import UserRepository
from app.db.session import get_db
from app.models.user import User
from app.services.auth_service import AuthService
from app.services.audit_service import AuditService
from app.services.trade_service import TradeService
from app.utils.errors import ForbiddenError, UnauthorizedError
from app.utils.security import decode_token

from functools import lru_cache
from app.agents.factory import make_gate, make_gateways, make_investigator
from app.rag.answerer import GroundedAnswerer
from app.rag.embedder import TitanEmbedder
from app.rag.ingest import IngestionPipeline
from app.rag.llm import NovaClient
from app.rag.retriever import Retriever
from app.rag.vector_store import OpenSearchVectorStore
from app.agents.workflow import TradeWorkflow
from app.services.document_service import DocumentService
from app.services.exception_service import ExceptionService
from app.services.payment_service import PaymentService
from app.services.settlement_service import SettlementService
from app.services.workflow_service import WorkflowService
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

@lru_cache
def get_embedder() -> TitanEmbedder:
    return TitanEmbedder()

@lru_cache
def get_store() -> OpenSearchVectorStore:
    return OpenSearchVectorStore()

@lru_cache
def get_llm() -> NovaClient:
    return NovaClient()

def get_retriever(embedder=Depends(get_embedder), store=Depends(get_store)) -> Retriever:
    return Retriever(embedder, store)

def get_answerer(retriever=Depends(get_retriever), llm=Depends(get_llm)) -> GroundedAnswerer:
    return GroundedAnswerer(retriever, llm)

def get_document_service(
    db: Session = Depends(get_db), embedder=Depends(get_embedder), store=Depends(get_store)
) -> DocumentService:
    return DocumentService(db, IngestionPipeline(embedder, store), store)

def get_workflow_service(
    db: Session = Depends(get_db), embedder=Depends(get_embedder),
    store=Depends(get_store), llm=Depends(get_llm),
) -> WorkflowService:
    payments, settlements = make_gateways(db)
    graph = TradeWorkflow(
        db, Retriever(embedder, store), llm, payments, settlements,
        investigator=make_investigator(db, llm),
    ).build()
    return WorkflowService(db, graph, gate=make_gate(db))

def get_approval_gate(db: Session = Depends(get_db)):
    return make_gate(db)

def get_exception_service(db: Session = Depends(get_db)) -> ExceptionService:
    return ExceptionService(db)

def get_payment_service(db: Session = Depends(get_db)) -> PaymentService:
    return PaymentService(db)

def get_settlement_service(db: Session = Depends(get_db)) -> SettlementService:
    return SettlementService(db)



def get_trade_service(db: Session = Depends(get_db)) -> TradeService:
    return TradeService(db)

def get_audit_service(db: Session = Depends(get_db)) -> AuditService:
    return AuditService(db)

def get_auth_service(db: Session = Depends(get_db)) -> AuthService:
    return AuthService(db)

def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:
    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        raise UnauthorizedError("Invalid or expired token")
    user = UserRepository(db).get_by_username(payload.get("sub", ""))
    if not user or not user.is_active:
        raise UnauthorizedError("User not found or inactive")
    return user

def require_roles(*roles: str):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise ForbiddenError(f"Role '{user.role}' is not allowed to perform this action")
        return user
    return checker