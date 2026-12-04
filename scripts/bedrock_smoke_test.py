import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config.settings import settings
from app.utils.aws import get_bedrock_client
from botocore.exceptions import BotoCoreError, ClientError

def test_embedding():
    client = get_bedrock_client()
    body = {
        "inputText": "FX spot trades settle T+2 unless otherwise agreed.",
        "dimensions": settings.embedding_dimensions,
        "normalize": True,
    }
    resp = client.invoke_model(
        modelId=settings.bedrock_embed_model_id,
        body=json.dumps(body),
        contentType="application/json",
        accept="application/json",
    )
    result = json.loads(resp["body"].read())
    print("Titan OK. vector length:", len(result["embedding"]),
          "| input tokens:", result["inputTextTokenCount"])

def test_llm():
    client = get_bedrock_client()
    resp = client.converse(
        modelId=settings.bedrock_llm_model_id,
        messages=[{"role": "user", "content": [
            {"text": "In one sentence, what is settlement risk in FX trading?"}
        ]}],
        inferenceConfig={"maxTokens": 150, "temperature": 0},
    )
    print("Nova OK:", resp["output"]["message"]["content"][0]["text"])
    print("Tokens:", resp["usage"])

def main() -> int:
    try:
        test_embedding()
        test_llm()
        return 0
    except (BotoCoreError, ClientError) as exc:
        print(f"Bedrock smoke test failed: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())