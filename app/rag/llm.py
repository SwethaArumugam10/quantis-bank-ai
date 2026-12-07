import logging
from botocore.exceptions import BotoCoreError, ClientError
from app.config.settings import settings
from app.utils.aws import get_bedrock_client
from app.utils.errors import ExternalServiceError

logger = logging.getLogger(__name__)

class NovaClient:
    def __init__(self, client=None):
        self.client = client or get_bedrock_client()

    def generate(self, system: str, user: str) -> tuple[str, dict]:
        try:
            resp = self.client.converse(
                modelId=settings.bedrock_llm_model_id,
                system=[{"text": system}],
                messages=[{"role": "user", "content": [{"text": user}]}],
                inferenceConfig={"maxTokens": settings.llm_max_tokens, "temperature": 0},
            )
        except (ClientError, BotoCoreError) as exc:
            logger.error("llm call failed: %s", exc)
            raise ExternalServiceError("Language model unavailable") from exc
        text = resp["output"]["message"]["content"][0]["text"]
        usage = resp.get("usage", {})
        logger.info("llm tokens in=%s out=%s", usage.get("inputTokens"), usage.get("outputTokens"))
        return text, usage

    def converse(self, system: str, messages: list, tool_config: dict | None = None) -> dict:
        kwargs = dict(
            modelId=settings.bedrock_llm_model_id,
            system=[{"text": system}],
            messages=messages,
            inferenceConfig={"maxTokens": settings.llm_max_tokens, "temperature": 0},
        )
        if tool_config:
            kwargs["toolConfig"] = tool_config
        try:
            resp = self.client.converse(**kwargs)
        except (ClientError, BotoCoreError) as exc:
            logger.error("llm converse failed: %s", exc)
            raise ExternalServiceError("Language model unavailable") from exc
        usage = resp.get("usage", {})
        logger.info(
            "llm tokens in=%s out=%s stop=%s",
            usage.get("inputTokens"),
            usage.get("outputTokens"),
            resp.get("stopReason"),
        )
        return resp