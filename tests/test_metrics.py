def test_metrics_use_route_templates(client):
    client.get("/health")
    client.get("/definitely-not-a-route")
    text = client.get("/metrics").text
    assert 'http_requests_total{method="GET",route="/health",status="200"}' in text
    assert 'route="unmatched"' in text
    assert "definitely-not-a-route" not in text