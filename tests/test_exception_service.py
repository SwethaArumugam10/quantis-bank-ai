import uuid

import pytest
from sqlalchemy import select

from app.config.settings import settings
from app.models.audit import AuditEvent
from app.services.exception_service import ExceptionService
from app.utils.errors import BusinessRuleError, ConflictError, NotFoundError
from tests.test_trade_agent import _add_trade


def _open_exception(service, trade_id, stage="verification"):
    return service.open(
        trade_id,
        stage,
        "COUNTERPARTY",
        "HIGH",
        "Counterparty is not approved",
        "Review the counterparty",
        None,
    )


def test_list_and_get_exceptions(db_session):
    trade = _add_trade(db_session, counterparty="ShadyCo Ltd")
    service = ExceptionService(db_session)
    record = _open_exception(service, trade.id)

    assert service.list("OPEN", limit=10, offset=0) == [record]
    assert service.list("RESOLVED", limit=10, offset=0) == []
    assert service.get(record.id).id == record.id
    event = db_session.scalar(
        select(AuditEvent).where(AuditEvent.action == "exception.opened")
    )
    assert event.actor == "agent:exception"
    assert event.details == {
        "exception_id": str(record.id),
        "stage": "verification",
        "category": "COUNTERPARTY",
        "severity": "HIGH",
        "llm_model": settings.bedrock_llm_model_id,
    }

    with pytest.raises(NotFoundError, match="Exception .* not found"):
        service.get(uuid.uuid4())


def test_resolve_retry_updates_trade_and_all_open_tickets(db_session):
    trade = _add_trade(db_session, counterparty="ShadyCo Ltd")
    service = ExceptionService(db_session)
    record = _open_exception(service, trade.id, stage="payment")
    second_record = service.open(
        trade.id,
        "verification",
        "PRICE_REVIEW",
        "MEDIUM",
        "Price requires review",
        "Review the price",
        None,
    )

    resolved = service.resolve(record.id, "RETRY", "SSI was corrected", "ops-user")

    assert trade.status == "PENDING_VERIFICATION"
    assert resolved.status == second_record.status == "RESOLVED"
    assert resolved.resolved_by == "ops-user"
    assert resolved.resolution_action == "RETRY"
    assert resolved.resolution_note == "SSI was corrected"
    resolution_event = db_session.scalar(
        select(AuditEvent).where(AuditEvent.action == "exception.resolved")
    )
    transition_event = db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.action == "trade.transition",
            AuditEvent.to_status == "PENDING_VERIFICATION",
        )
    )
    assert resolution_event.actor == "ops-user"
    assert resolution_event.details == {
        "exception_id": str(record.id),
        "status": "RESOLVED",
        "reason": "exception_retried",
    }
    assert transition_event.actor == "ops-user"

    with pytest.raises(ConflictError, match="Exception is already resolved"):
        service.resolve(record.id, "RETRY", "Again", "ops-user")


def test_settlement_exception_can_be_cancelled_but_not_retried(db_session):
    trade = _add_trade(db_session)
    service = ExceptionService(db_session)
    record = _open_exception(service, trade.id, stage="settlement")

    with pytest.raises(BusinessRuleError, match="Only verification and payment"):
        service.resolve(record.id, "RETRY", "Retry", "ops-user")

    resolved = service.resolve(record.id, "CANCEL", "Cancel settlement", "ops-user")

    assert trade.status == "CANCELLED"
    assert resolved.status == "RESOLVED"
    assert resolved.resolution_action == "CANCEL"
