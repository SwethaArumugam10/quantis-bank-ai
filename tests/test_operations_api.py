import uuid
from datetime import date
from decimal import Decimal

import pytest

from app.api.deps import get_embedder, get_llm, get_store
from app.main import app
from app.models.operations import ExceptionRecord, StandingInstruction
from app.models.trade import Trade
from app.services.payment_service import PaymentService
from tests.test_rag_api import FakeEmbedder, FakeLLM, FakeStore

BODY = {
    "trade_type": "FX_SPOT",
    "counterparty": "Barclays",
    "currency": "EUR",
    "notional": "1000000.00",
    "price": "1.085000",
    "trade_date": "2030-01-02",
    "settlement_date": "2030-01-04",
}


@pytest.fixture
def wf(client, db_session):
    llm = FakeLLM()
    llm.reply = "Explained [1]."
    app.dependency_overrides[get_embedder] = lambda: FakeEmbedder()
    app.dependency_overrides[get_store] = lambda: FakeStore()
    app.dependency_overrides[get_llm] = lambda: llm
    db_session.add(
        StandingInstruction(
            counterparty="Barclays",
            currency="EUR",
            account_number="MOCK-BARC-EUR-0001",
            bank_bic="MOCKGB2L",
            is_active=True,
        )
    )
    db_session.commit()


def _create(client, headers, **over):
    response = client.post("/api/v1/trades", json={**BODY, **over}, headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


def test_run_requires_ops(client, wf, auth_headers):
    tina = auth_headers("tina", "trader")
    trade_id = _create(client, tina)
    assert client.post(f"/api/v1/trades/{trade_id}/run").status_code == 401
    assert client.post(f"/api/v1/trades/{trade_id}/run", headers=tina).status_code == 403


def test_run_unknown_trade_404(client, wf, auth_headers):
    response = client.post(
        f"/api/v1/trades/{uuid.uuid4()}/run",
        headers=auth_headers("olga", "ops"),
    )
    assert response.status_code == 404


def test_clean_trade_run_and_views(client, wf, auth_headers):
    tina, olga = auth_headers("tina", "trader"), auth_headers("olga", "ops")
    trade_id = _create(client, tina)
    response = client.post(f"/api/v1/trades/{trade_id}/run", headers=olga)
    assert response.status_code == 200
    assert response.json()["outcome"] == "MONITORING_SETTLEMENT"
    payment = client.get(f"/api/v1/trades/{trade_id}/payment", headers=tina).json()
    assert payment["status"] == "VALIDATED"
    assert payment["beneficiary_account"] == "****0001"
    assert client.get(
        f"/api/v1/trades/{trade_id}/settlement", headers=tina
    ).json()["status"] == "PENDING"


def test_payment_view_404_before_run(client, wf, auth_headers):
    tina = auth_headers("tina", "trader")
    trade_id = _create(client, tina)
    assert client.get(
        f"/api/v1/trades/{trade_id}/payment", headers=tina
    ).status_code == 404


def _make_exception(client, auth_headers):
    tina, olga = auth_headers("tina", "trader"), auth_headers("olga", "ops")
    trade_id = _create(client, tina, currency="JPY")
    outcome = client.post(
        f"/api/v1/trades/{trade_id}/run", headers=olga
    ).json()
    assert outcome["outcome"] == "EXCEPTION_OPEN"
    return trade_id, outcome["exception_id"], tina, olga


def test_exception_queue_and_retry(client, wf, auth_headers):
    trade_id, exception_id, tina, olga = _make_exception(client, auth_headers)
    queue = client.get("/api/v1/exceptions?status=OPEN", headers=tina).json()
    assert [exception["id"] for exception in queue] == [exception_id]
    assert queue[0]["category"] == "STANDING_INSTRUCTION"

    response = client.post(
        f"/api/v1/exceptions/{exception_id}/resolve",
        json={"action": "RETRY", "note": "SSI added"},
        headers=olga,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "RESOLVED"
    assert response.json()["resolved_by"] == "olga"
    assert client.get(
        f"/api/v1/trades/{trade_id}", headers=tina
    ).json()["status"] == "PENDING_VERIFICATION"
    assert client.post(
        f"/api/v1/exceptions/{exception_id}/resolve",
        json={"action": "RETRY", "note": "again"},
        headers=olga,
    ).status_code == 409


def test_cancel_resolution(client, wf, auth_headers):
    trade_id, exception_id, tina, olga = _make_exception(client, auth_headers)
    client.post(
        f"/api/v1/exceptions/{exception_id}/resolve",
        json={"action": "CANCEL", "note": "bad ccy"},
        headers=olga,
    )
    assert client.get(
        f"/api/v1/trades/{trade_id}", headers=tina
    ).json()["status"] == "CANCELLED"


def test_trader_cannot_resolve(client, wf, auth_headers):
    _, exception_id, tina, _ = _make_exception(client, auth_headers)
    response = client.post(
        f"/api/v1/exceptions/{exception_id}/resolve",
        json={"action": "CANCEL", "note": "nope"},
        headers=tina,
    )
    assert response.status_code == 403


def test_settlement_exception_cannot_be_retried(
    client, wf, db_session, auth_headers
):
    tina, olga = auth_headers("tina", "trader"), auth_headers("olga", "ops")
    trade_id = _create(client, tina)
    trade = db_session.get(Trade, uuid.UUID(trade_id))
    trade.status = "EXCEPTION"
    record = ExceptionRecord(
        trade_id=trade.id,
        stage="settlement",
        category="FAILED_SETTLEMENT",
        severity="HIGH",
        detail="x",
        suggested_action="y",
    )
    db_session.add(record)
    db_session.commit()
    response = client.post(
        f"/api/v1/exceptions/{record.id}/resolve",
        json={"action": "RETRY", "note": "try"},
        headers=olga,
    )
    assert response.status_code == 422


def test_rejected_payment_is_amended_not_duplicated(db_session, wf):
    trade_id = uuid.uuid4()
    trade_row = Trade(
        id=trade_id,
        trade_ref="T-AMEND",
        trade_type="FX_SPOT",
        counterparty="Barclays",
        currency="EUR",
        notional=Decimal("1000"),
        price=Decimal("1"),
        trade_date=date(2030, 1, 2),
        settlement_date=date(2030, 1, 4),
    )
    db_session.add(trade_row)
    db_session.commit()
    service = PaymentService(db_session)
    trade = {
        "trade_id": str(trade_id),
        "trade_ref": "T-AMEND",
        "counterparty": "Barclays",
        "currency": "EUR",
        "notional": "1000.00",
        "settlement_date": "2030-01-04",
    }
    first = service.create_payment(trade)
    service.set_status(first["payment_ref"], "REJECTED", "stale")
    instruction = db_session.query(StandingInstruction).one()
    instruction.account_number = "MOCK-BARC-EUR-0002"
    db_session.commit()

    again = service.create_payment(trade)
    assert again["payment_ref"] == first["payment_ref"]
    assert again["status"] == "INSTRUCTED"
    assert again["beneficiary_account"] == "MOCK-BARC-EUR-0002"
