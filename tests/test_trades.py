import uuid

from sqlalchemy import select

from app.models.audit import AuditEvent
from app.models.operations import Approval
from app.services.trade_service import TradeService

VALID = {
    "trade_type": "FX_SPOT", "counterparty": "Barclays", "currency": "EUR",
    "notional": "1000000.00", "price": "1.085000",
    "trade_date": "2026-12-03", "settlement_date": "2026-12-05",
}

def test_create_trade_records_creator(client, db_session, auth_headers):
    h = auth_headers("tina", "trader")
    r = client.post("/api/v1/trades", json=VALID, headers=h)
    assert r.status_code == 201
    assert r.json()["status"] == "PENDING_VERIFICATION"
    assert r.json()["created_by"] == "tina"
    event = db_session.scalar(
        select(AuditEvent).where(AuditEvent.action == "trade.created")
    )
    assert event.actor == "tina"
    assert event.details == {"reason": "trade_created"}


def test_verification_opens_approval(client, db_session, auth_headers):
    headers = auth_headers("tina", "trader")
    trade_id = client.post(
        "/api/v1/trades",
        json=VALID,
        headers=headers,
    ).json()["id"]

    trade = TradeService(db_session).apply_verification(
        uuid.UUID(trade_id),
        "PENDING_APPROVAL",
    )
    approval = db_session.scalar(
        select(Approval).where(Approval.trade_id == trade.id)
    )

    assert trade.status == "PENDING_APPROVAL"
    assert approval.status == "PENDING"
    assert approval.requested_by == "tina"


def test_update_records_actor(client, db_session, auth_headers):
    headers = auth_headers("tina", "trader")
    trade_id = client.post(
        "/api/v1/trades",
        json=VALID,
        headers=headers,
    ).json()["id"]

    response = client.patch(
        f"/api/v1/trades/{trade_id}",
        json={"counterparty": "HSBC"},
        headers=headers,
    )
    event = db_session.scalar(
        select(AuditEvent).where(AuditEvent.action == "trade.updated")
    )

    assert response.status_code == 200
    assert event.actor == "tina"
    assert event.details == {"reason": "trade_fields_updated"}


def test_requires_token(client):
    assert client.post("/api/v1/trades", json=VALID).status_code == 401

def test_rejects_settlement_before_trade_date(client, auth_headers):
    h = auth_headers("tina", "trader")
    bad = {**VALID, "settlement_date": "2026-12-01"}
    assert client.post("/api/v1/trades", json=bad, headers=h).status_code == 422

def test_get_unknown_trade_returns_404(client, auth_headers):
    h = auth_headers("tina", "trader")
    r = client.get("/api/v1/trades/00000000-0000-0000-0000-000000000000", headers=h)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"

def test_trader_cannot_cancel(client, auth_headers):
    h = auth_headers("tina", "trader")
    trade_id = client.post("/api/v1/trades", json=VALID, headers=h).json()["id"]
    assert client.post(f"/api/v1/trades/{trade_id}/cancel", headers=h).status_code == 403

def test_cancel_twice_conflicts(client, db_session, auth_headers):
    maker = auth_headers("tina", "trader")
    ops = auth_headers("olga", "ops")
    trade_id = client.post("/api/v1/trades", json=VALID, headers=maker).json()["id"]
    assert client.post(f"/api/v1/trades/{trade_id}/cancel", headers=ops).status_code == 200
    event = db_session.scalar(
        select(AuditEvent).where(AuditEvent.action == "trade.cancelled")
    )
    assert event.actor == "olga"
    assert client.post(f"/api/v1/trades/{trade_id}/cancel", headers=ops).status_code == 409


def test_every_status_the_workflow_uses_can_be_listed():
    from app.models.schemas import TradeStatus
    from app.services.trade_service import TRANSITIONS
    used = set(TRANSITIONS) | {s for targets in TRANSITIONS.values() for s in targets}
    assert used <= {s.value for s in TradeStatus}