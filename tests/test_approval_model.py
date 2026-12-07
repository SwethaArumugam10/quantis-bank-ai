from datetime import date
from decimal import Decimal

from app.models.operations import Approval
from app.models.trade import Trade


def test_approval_request_defaults_to_pending(db_session):
    trade = Trade(
        trade_ref="TRD-APPROVAL-1",
        trade_type="FX_SPOT",
        counterparty="Barclays",
        currency="EUR",
        notional=Decimal("1000.00"),
        price=Decimal("1.085000"),
        trade_date=date(2026, 12, 7),
        settlement_date=date(2026, 12, 9),
        created_by="tina",
    )
    db_session.add(trade)
    db_session.flush()

    approval = Approval(trade_id=trade.id, requested_by="tina")
    db_session.add(approval)
    db_session.commit()

    assert approval.status == "PENDING"
    assert approval.requested_by == "tina"
    assert approval.requested_at is not None
    assert approval.decided_by is None
    assert approval.decided_at is None
