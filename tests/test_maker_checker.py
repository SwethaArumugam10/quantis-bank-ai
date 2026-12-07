import uuid
from sqlalchemy import select

from app.api.deps import get_approval_gate, get_trade_service
from app.main import app
from app.models.audit import AuditEvent
from app.models.operations import Approval
from app.models.trade import Trade
from tests.test_trades import VALID

def _pending_trade(client, db, maker_headers, created_by=None):
    trade_id = client.post("/api/v1/trades", json=VALID, headers=maker_headers).json()["id"]
    trade = db.get(Trade, uuid.UUID(trade_id))
    trade.status = "PENDING_APPROVAL"
    if created_by:
        trade.created_by = created_by
    db.commit()
    return trade_id

APPROVE = {"decision": "APPROVE", "comment": "looks fine"}

def test_approver_can_approve_someone_elses_trade(client, db_session, auth_headers):
    maker = auth_headers("tina", "trader")
    approver = auth_headers("alex", "approver")
    trade_id = _pending_trade(client, db_session, maker)
    r = client.post(f"/api/v1/trades/{trade_id}/decision", json=APPROVE, headers=approver)
    assert r.status_code == 200
    assert r.json()["status"] == "APPROVED"
    approval = db_session.scalar(
        select(Approval).where(Approval.trade_id == uuid.UUID(trade_id))
    )
    assert approval.status == "APPROVED"
    assert approval.decided_by == "alex"
    event = db_session.scalar(
        select(AuditEvent).where(AuditEvent.action == "approval.approved")
    )
    assert event.actor == "alex"
    assert event.details == {
        "approval_id": str(approval.id),
        "status": "APPROVED",
    }

def test_decision_resumes_paused_approval_gate(client, db_session, auth_headers):
    maker = auth_headers("tina", "trader")
    approver = auth_headers("alex", "approver")
    trade_id = _pending_trade(client, db_session, maker)
    trade = db_session.get(Trade, uuid.UUID(trade_id))
    calls = []

    class Gate:
        def resume(self, requested_trade_id, body, user):
            calls.append((requested_trade_id, body.decision, user.username))
            return trade

    class Service:
        def decide(self, *args):
            raise AssertionError("status-driven decision should not run after gate resume")

    app.dependency_overrides[get_approval_gate] = lambda: Gate()
    app.dependency_overrides[get_trade_service] = lambda: Service()
    response = client.post(
        f"/api/v1/trades/{trade_id}/decision", json=APPROVE, headers=approver
    )

    assert response.status_code == 200
    assert calls == [(uuid.UUID(trade_id), "APPROVE", "alex")]

def test_maker_cannot_approve_own_trade(client, db_session, auth_headers):
    maker = auth_headers("tina", "trader")
    approver = auth_headers("alex", "approver")
    trade_id = _pending_trade(client, db_session, maker, created_by="alex")
    r = client.post(f"/api/v1/trades/{trade_id}/decision", json=APPROVE, headers=approver)
    assert r.status_code == 403
    event = db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.action == "approval.denied_maker_checker"
        )
    )
    assert event.actor == "alex"
    assert event.details == {"reason": "maker_checker_violation"}

def test_trader_cannot_decide(client, db_session, auth_headers):
    maker = auth_headers("tina", "trader")
    trade_id = _pending_trade(client, db_session, maker)
    assert client.post(f"/api/v1/trades/{trade_id}/decision", json=APPROVE, headers=maker).status_code == 403

def test_cannot_decide_trade_not_pending(client, auth_headers):
    maker = auth_headers("tina", "trader")
    approver = auth_headers("alex", "approver")
    trade_id = client.post("/api/v1/trades", json=VALID, headers=maker).json()["id"]
    r = client.post(f"/api/v1/trades/{trade_id}/decision", json=APPROVE, headers=approver)
    assert r.status_code == 409