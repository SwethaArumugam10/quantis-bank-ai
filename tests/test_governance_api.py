from app.services.trade_service import TradeService
from tests.test_trade_agent import _add_trade


def test_approver_inbox_lists_pending_approval(client, db_session, auth_headers):
    trade = _add_trade(db_session, created_by="tina")
    TradeService(db_session).apply_verification(trade.id, "PENDING_APPROVAL")

    response = client.get(
        "/api/v1/approvals",
        headers=auth_headers("alex", "approver"),
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["trade_id"] == str(trade.id)
    assert response.json()[0]["requested_by"] == "tina"
    assert response.json()[0]["status"] == "PENDING"


def test_audit_search_and_trade_timeline(client, db_session, auth_headers):
    trade = _add_trade(db_session)
    TradeService(db_session).apply_verification(trade.id, "VERIFIED")
    headers = auth_headers("olga", "ops")

    search = client.get(
        "/api/v1/audit?action=trade.verified",
        headers=headers,
    )
    timeline = client.get(
        f"/api/v1/trades/{trade.id}/audit",
        headers=headers,
    )

    assert search.status_code == 200
    assert len(search.json()) == 1
    assert search.json()[0]["actor"] == "agent:verification"
    assert timeline.status_code == 200
    assert [event["action"] for event in timeline.json()] == ["trade.verified"]
