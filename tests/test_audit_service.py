import uuid

import pytest
from sqlalchemy import select

from app.models.audit import AuditEvent
from app.services.audit_service import AuditService


def test_record_accepts_structured_details_only(db_session):
    trade_id = uuid.uuid4()
    approval_id = uuid.uuid4()
    AuditService.record(
        db_session,
        action="trade.approved",
        entity_type="trade",
        entity_id=str(trade_id),
        details={
            "approval_id": approval_id,
            "trade_id": trade_id,
            "status": "APPROVED",
            "reason": "risk_check_passed",
        },
    )
    db_session.flush()

    event = db_session.scalar(select(AuditEvent))
    assert event.details == {
        "approval_id": str(approval_id),
        "trade_id": str(trade_id),
        "status": "APPROVED",
        "reason": "risk_check_passed",
    }


@pytest.mark.parametrize(
    "details",
    [
        {"document_text": "arbitrary text"},
        {"reason": "approval granted after review"},
        {"status": "pending approval"},
        {"account_id": "not-a-uuid"},
        {"account_id": "1234567890123456"},
        {"api_token": "untrusted-value"},
    ],
)
def test_record_rejects_unstructured_or_free_text_details(db_session, details):
    with pytest.raises(ValueError):
        AuditService.record(
            db_session,
            action="trade.updated",
            entity_type="trade",
            entity_id="trade-1",
            details=details,
        )


def test_record_uses_caller_transaction_without_committing(db_session):
    AuditService.record(
        db_session,
        action="trade.created",
        entity_type="trade",
        entity_id="trade-1",
    )

    assert len(db_session.new) == 1
    db_session.rollback()
    assert db_session.scalar(select(AuditEvent)) is None


def test_list_filters_and_orders_by_sequential_id(db_session):
    AuditService.record(
        db_session,
        action="trade.created",
        entity_type="trade",
        entity_id="trade-1",
        actor="tina",
        to_status="PENDING_VERIFICATION",
    )
    AuditService.record(
        db_session,
        action="trade.approved",
        entity_type="trade",
        entity_id="trade-1",
        actor="olga",
        from_status="PENDING_APPROVAL",
        to_status="APPROVED",
    )
    AuditService.record(
        db_session,
        action="payment.created",
        entity_type="payment",
        entity_id="payment-1",
    )
    db_session.commit()

    service = AuditService(db_session)
    descending = service.list(entity_type="trade", entity_id="trade-1")
    ascending = service.list(
        entity_type="trade",
        entity_id="trade-1",
        ascending=True,
    )

    assert [event.action for event in descending] == [
        "trade.approved",
        "trade.created",
    ]
    assert [event.id for event in descending] == sorted(
        (event.id for event in descending),
        reverse=True,
    )
    assert [event.action for event in ascending] == [
        "trade.created",
        "trade.approved",
    ]
    assert [
        event.action
        for event in service.list(action="payment.created", limit=1)
    ] == ["payment.created"]
