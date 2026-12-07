from sqlalchemy.orm import Session
from app.agents.investigator import DirectInvestigationGateway, Investigator
from app.agents.ports import PaymentGateway, SettlementGateway
from app.agents.workflow import TradeWorkflow
from app.config.settings import settings
from app.mcp.gateways import (
    MCPInvestigationGateway,
    MCPPaymentGateway,
    MCPSettlementGateway,
)
from app.rag.embedder import TitanEmbedder
from app.rag.llm import NovaClient
from app.rag.retriever import Retriever
from app.rag.vector_store import OpenSearchVectorStore
from app.services.investigation_service import InvestigationService
from app.services.payment_service import PaymentService
from app.services.settlement_service import SettlementService
from app.services.workflow_service import WorkflowService
from app.agents.approval_gate import ApprovalGate
from app.agents.checkpointing import get_checkpointer

def make_gate(db):
    return ApprovalGate(db, get_checkpointer()) if settings.use_approval_graph else None

def make_gateways(db: Session) -> tuple[PaymentGateway, SettlementGateway]:
    if settings.use_mcp:
        return MCPPaymentGateway(), MCPSettlementGateway()
    return PaymentService(db), SettlementService(db)


def make_investigator(db: Session, llm: NovaClient) -> Investigator | None:
    if not settings.investigator_enabled:
        return None
    gateway = (
        MCPInvestigationGateway()
        if settings.use_mcp
        else DirectInvestigationGateway(InvestigationService(db))
    )
    return Investigator(llm, gateway)


def build_workflow(db: Session):
    retriever = Retriever(TitanEmbedder(), OpenSearchVectorStore())
    llm = NovaClient()
    payments, settlements = make_gateways(db)
    return TradeWorkflow(
        db,
        retriever,
        llm,
        payments,
        settlements,
        investigator=make_investigator(db, llm),
    ).build()



def build_workflow_service(db: Session) -> WorkflowService:
    return WorkflowService(db, build_workflow(db), gate=make_gate(db))