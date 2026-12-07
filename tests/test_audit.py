from decimal import Decimal

from sqlalchemy import select

from app.agents.trade_agent import TradeVerificationAgent
from app.models.audit import AuditEvent
from app.models.operations import Approval
from app.services.trade_service import TradeService
from tests.test_maker_checker import APPROVE, _pending_trade
from tests.test_trade_agent import FakeLLM, FakeRetriever, _add_trade
from tests.test_trades import VALID


def _events(db, **filters):
    return list(
        db.scalars(
            select(AuditEvent)
            .filter_by(**filters)
            .order_by(AuditEvent.id)
        )
    )


def test_correlation_id_generated_and_echoed(client):
    assert len(client.get("/health").headers["x-correlation-id"]) == 32


def test_safe_incoming_id_is_kept(client):
    response = client.get(
        "/health",
        headers={"X-Correlation-ID": "demo-flow-0001"},
    )
    assert response.headers["x-correlation-id"] == "demo-flow-0001"


def test_unsafe_incoming_id_is_replaced(client):
    response = client.get(
        "/health",
        headers={"X-Correlation-ID": "bad id with spaces!"},
    )
    assert response.headers["x-correlation-id"] != "bad id with spaces!"
    assert len(response.headers["x-correlation-id"]) == 32


def test_trade_creation_is_audited_with_correlation_id(
    client,
    db_session,
    auth_headers,
):
    headers = {
        **auth_headers("tina", "trader"),
        "X-Correlation-ID": "audit-test-0001",
    }
    trade_id = client.post(
        "/api/v1/trades",
        json=VALID,
        headers=headers,
    ).json()["id"]
    [event] = _events(
        db_session,
        entity_id=trade_id,
        action="trade.created",
    )

    assert event.actor == "tina"
    assert event.correlation_id == "audit-test-0001"
    assert event.to_status == "PENDING_VERIFICATION"


def test_large_trade_opens_pending_approval(db_session):
    trade = _add_trade(db_session, notional=Decimal("8000000"))
    TradeVerificationAgent(
        db_session,
        FakeRetriever(),
        FakeLLM(),
    ).build().invoke({"trade_id": str(trade.id)})

    [approval] = db_session.scalars(select(Approval)).all()
    assert approval.status == "PENDING"
    assert approval.trade_id == trade.id
    [event] = _events(
        db_session,
        entity_id=str(trade.id),
        action="trade.verified",
    )
    assert event.actor == "agent:verification"
    assert event.to_status == "PENDING_APPROVAL"


def test_decision_closes_approval_and_is_audited(
    client,
    db_session,
    auth_headers,
):
    maker = auth_headers("tina", "trader")
    approver = auth_headers("alex", "approver")
    trade_id = _pending_trade(client, db_session, maker)

    response = client.post(
        f"/api/v1/trades/{trade_id}/decision",
        json=APPROVE,
        headers=approver,
    )

    assert response.status_code == 200
    approval = db_session.scalars(select(Approval)).one()
    assert approval.status == "APPROVED"
    assert approval.decided_by == "alex"
    assert _events(
        db_session,
        entity_id=trade_id,
        action="approval.approved",
    )


def test_denied_maker_checker_attempt_is_audited(
    client,
    db_session,
    auth_headers,
):
    maker = auth_headers("tina", "trader")
    approver = auth_headers("alex", "approver")
    trade_id = _pending_trade(
        client,
        db_session,
        maker,
        created_by="alex",
    )
    response = client.post(
        f"/api/v1/trades/{trade_id}/decision",
        json=APPROVE,
        headers=approver,
    )

    assert response.status_code == 403
    assert _events(
        db_session,
        entity_id=trade_id,
        action="approval.denied_maker_checker",
    )
    trade_response = client.get(
        f"/api/v1/trades/{trade_id}",
        headers=approver,
    )
    assert trade_response.json()["status"] == "PENDING_APPROVAL"


def test_cancelling_withdraws_pending_approval(db_session):
    trade = _add_trade(db_session, notional=Decimal("8000000"))
    TradeVerificationAgent(
        db_session,
        FakeRetriever(),
        FakeLLM(),
    ).build().invoke({"trade_id": str(trade.id)})

    TradeService(db_session).cancel(trade.id, "olga")

    assert db_session.scalars(select(Approval)).one().status == "WITHDRAWN"


def test_audit_api_is_role_restricted_and_ordered(client, auth_headers):
    maker = auth_headers("tina", "trader")
    ops = auth_headers("olga", "ops")
    trade_id = client.post(
        "/api/v1/trades",
        json=VALID,
        headers=maker,
    ).json()["id"]
    client.post(
        f"/api/v1/trades/{trade_id}/cancel",
        headers=ops,
    )

    assert client.get("/api/v1/audit", headers=maker).status_code == 403
    timeline = client.get(
        f"/api/v1/trades/{trade_id}/audit",
        headers=ops,
    ).json()
    assert [event["action"] for event in timeline] == [
        "trade.created",
        "trade.cancelled",
    ]
    assert timeline[1]["actor"] == "olga"
    assert timeline[1]["from_status"] == "PENDING_VERIFICATION"
