import pytest
from botocore.exceptions import ClientError

from app.rag.llm import NovaClient
from app.utils.errors import ExternalServiceError


class FakeBedrockClient:
    def __init__(self, response=None, error=None):
        self.response = response or {
            "output": {"message": {"content": [{"text": "answer"}]}},
            "usage": {"inputTokens": 12, "outputTokens": 4},
            "stopReason": "tool_use",
        }
        self.error = error
        self.kwargs = None

    def converse(self, **kwargs):
        self.kwargs = kwargs
        if self.error:
            raise self.error
        return self.response


def test_converse_passes_tools_and_returns_response():
    client = FakeBedrockClient()
    nova = NovaClient(client)
    messages = [{"role": "user", "content": [{"text": "hello"}]}]
    tool_config = {"tools": [{"toolSpec": {"name": "lookup"}}]}

    result = nova.converse("system", messages, tool_config)

    assert result["stopReason"] == "tool_use"
    assert client.kwargs["messages"] == messages
    assert client.kwargs["toolConfig"] == tool_config
    assert client.kwargs["system"] == [{"text": "system"}]


def test_converse_without_tool_config_omits_tool_config():
    client = FakeBedrockClient()

    NovaClient(client).converse("system", [])

    assert "toolConfig" not in client.kwargs


def test_converse_maps_bedrock_errors():
    client = FakeBedrockClient(
        error=ClientError(
            {"Error": {"Code": "InternalError", "Message": "failed"}},
            "Converse",
        )
    )

    with pytest.raises(ExternalServiceError, match="Language model unavailable"):
        NovaClient(client).converse("system", [])
