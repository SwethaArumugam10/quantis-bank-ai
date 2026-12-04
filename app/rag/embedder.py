import json
import logging
from concurrent.futures import ThreadPoolExecutor
from botocore.exceptions import BotoCoreError, ClientError
from app.config.settings import settings
from app.utils.aws import get_bedrock_client
from app.utils.errors import ExternalServiceError

logger = logging.getLogger(__name__)

class TitanEmbedder:
    def __init__(self, client=None):
        self.client = client or get_bedrock_client()

    def embed_text(self, text: str) -> list[float]:
        if not text.strip():
            raise ValueError("Cannot embed empty text")
        body = {
            "inputText": text,
            "dimensions": settings.embedding_dimensions,
            "normalize": True,
        }
        try:
            resp = self.client.invoke_model(
                modelId=settings.bedrock_embed_model_id,
                body=json.dumps(body),
                contentType="application/json",
                accept="application/json",
            )
        except (ClientError, BotoCoreError) as exc:
            logger.error("embedding call failed: %s", exc)
            raise ExternalServiceError("Embedding service unavailable") from exc
        data = json.loads(resp["body"].read())
        logger.debug("embedded tokens=%s", data.get("inputTextTokenCount"))
        return data["embedding"]

    def embed_many(self, texts: list[str], max_workers: int = 4) -> list[list[float]]:
        # Titan takes one text per call, so run a few in parallel.
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            return list(pool.map(self.embed_text, texts))