from types import SimpleNamespace
from app.config.settings import settings
from app.rag import vector_store

def _patch(monkeypatch):
    captured = {}
    monkeypatch.setattr(vector_store, "OpenSearch", lambda **kw: captured.update(kw))
    monkeypatch.setattr(vector_store, "AWSV4SignerAuth",
                        lambda creds, region, service: ("signed", region, service))
    monkeypatch.setattr(vector_store.boto3, "Session",
                        lambda **kw: SimpleNamespace(get_credentials=lambda: object()))
    return captured

def test_default_client_is_unsigned(monkeypatch):
    captured = _patch(monkeypatch)
    monkeypatch.setattr(settings, "opensearch_auth", "none")
    vector_store.make_opensearch_client()
    assert "http_auth" not in captured

def test_sigv4_client_is_signed_and_uses_tls(monkeypatch):
    captured = _patch(monkeypatch)
    monkeypatch.setattr(settings, "opensearch_auth", "sigv4")
    vector_store.make_opensearch_client()
    assert captured["http_auth"] == ("signed", settings.aws_region, "es")
    assert captured["use_ssl"] is True and captured["verify_certs"] is True


def test_store_constructs_with_default_client(monkeypatch):
   monkeypatch.setattr(vector_store, "OpenSearch", lambda **kw: object())
   monkeypatch.setattr(settings, "opensearch_auth", "none")
   assert vector_store.OpenSearchVectorStore().client is not None