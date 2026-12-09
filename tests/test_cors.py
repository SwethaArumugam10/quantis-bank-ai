def _preflight(client, origin):
    return client.options("/api/v1/trades", headers={
        "Origin": origin, "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization"})

def test_frontend_origin_is_allowed(client):
    r = _preflight(client, "http://localhost:5173")
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"

def test_other_origin_is_not_allowed(client):
    assert "access-control-allow-origin" not in _preflight(client, "http://evil.example").headers