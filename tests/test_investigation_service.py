from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid

import pytest

from app.models.operations import ExceptionRecord, Payment, Settlement
from app.services.investigation_service import InvestigationService
from app.utils.errors import BusinessRuleError, NotFoundError
from tests.test_trade_agent import _add_trade


def test_get_trade_returns_read_only_summary(db_session):
    trade = _add_trade(db_session)

    result = InvestigationService(db_session).get_trade(str(trade.id))

    assert result == {
        "trade_ref": "T1",
        "status": "PENDING_VERIFICATION",
        "trade_type": "FX_SPOT",
        "counterparty": "Barclays",
        "currency": "EUR",
        "notional": "1000000",
        "trade_date": "2026-12-03",
        "settlement_date": "2026-12-07",
        "created_by": "system",
    }
    assert not db_session.new
    assert not db_session.dirty
    assert not db_session.deleted


def test_get_payment_masks_account_and_missing_payment_is_none(db_session):
    trade = _add_trade(db_session)
    payment = Payment(
        payment_ref="PAY-INVESTIGATION",
        trade_id=trade.id,
        currency="EUR",
        amount=Decimal("1000.00"),
        beneficiary="Barclays",
        beneficiary_account="MOCK-BARC-EUR-0001",
        value_date=date(2026, 12, 7),
        status="VALIDATED",
    )
    db_session.add(payment)
    db_session.commit()
    service = InvestigationService(db_session)

    result = service.get_trade_payment(str(trade.id))
    assert result["payment_ref"] == "PAY-INVESTIGATION"
    assert result["beneficiary_account"] == "****0001"
    assert service.get_trade_payment(str(uuid.uuid4())) is None


def test_get_settlement_and_missing_settlement(db_session):
    trade = _add_trade(db_session)
    db_session.add(
        Settlement(
            trade_id=trade.id,
            expected_date=date(2026, 12, 7),
            status="FAILED",
            failure_reason="No funds",
        )
    )
    db_session.commit()
    service = InvestigationService(db_session)

    assert service.get_trade_settlement(str(trade.id)) == {
        "status": "FAILED",
        "expected_date": "2026-12-07",
        "failure_reason": "No funds",
        "confirmed_at": None,
    }
    assert service.get_trade_settlement(str(uuid.uuid4())) is None


def test_exception_history_is_newest_first_and_limited_to_ten(db_session):
    trade = _add_trade(db_session)
    now = datetime.now(timezone.utc)
    db_session.add_all(
        [
            ExceptionRecord(
                trade_id=trade.id,
                stage="payment",
                category=f"TEST_{index}",
                severity="LOW",
                detail=f"detail {index}",
                suggested_action="review",
                created_at=now + timedelta(seconds=index),
            )
            for index in range(12)
        ]
    )
    db_session.commit()

    history = InvestigationService(db_session).get_exception_history(str(trade.id))

    assert len(history) == 10
    assert history[0]["category"] == "TEST_11"
    assert history[-1]["category"] == "TEST_2"


def test_get_trade_validates_uuid_and_reports_missing_trade(db_session):
    service = InvestigationService(db_session)

    with pytest.raises(BusinessRuleError, match="trade_id must be a UUID"):
        service.get_trade("not-a-uuid")
    with pytest.raises(NotFoundError):
        service.get_trade(str(uuid.uuid4()))
