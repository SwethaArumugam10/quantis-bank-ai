VALID = {
    "trade_type": "FX_SPOT", "counterparty": "Barclays", "currency": "EUR",
    "notional": "1000000.00", "price": "1.085000",
    "trade_date": "2026-12-03", "settlement_date": "2026-12-05",
}

def test_create_trade(client):
    r = client.post("/api/v1/trades", json=VALID)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "PENDING_VERIFICATION"
    assert body["trade_ref"].startswith("TRD-")

def test_rejects_settlement_before_trade_date(client):
    bad = {**VALID, "settlement_date": "2026-12-01"}
    assert client.post("/api/v1/trades", json=bad).status_code == 422

def test_get_unknown_trade_returns_404(client):
    r = client.get("/api/v1/trades/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"

def test_cancel_twice_conflicts(client):
    trade_id = client.post("/api/v1/trades", json=VALID).json()["id"]
    assert client.post(f"/api/v1/trades/{trade_id}/cancel").status_code == 200
    assert client.post(f"/api/v1/trades/{trade_id}/cancel").status_code == 409