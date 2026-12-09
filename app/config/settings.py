from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "Quantis Bank AI"
    environment: str = "dev"          # dev | staging | prod
    log_level: str = "INFO"
    database_url: str
    test_database_url: str = ""
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    use_approval_graph: bool = False


    aws_region: str = "us-east-1"
    aws_profile: str = ""     # empty in AWS: the task role is used
    bedrock_embed_model_id: str = "amazon.titan-embed-text-v2:0"
    bedrock_llm_model_id: str = "us.amazon.nova-pro-v1:0"
    embedding_dimensions: int = 1024
    opensearch_url: str = "http://localhost:9200"
    opensearch_index: str = "quantis-docs"
    retrieval_min_score: float = 0.0
    max_upload_mb: int = 10
    rag_top_k: int = 5
    llm_max_tokens: int = 600
    use_mcp: bool = False
    mcp_timeout_seconds: int = 30
    mcp_retry_attempts: int = Field(default=3, ge=1)
    mcp_trade_url: str = ""  # empty = use stdio
    mcp_trade_token: str = ""
    investigator_enabled: bool = False
    investigator_max_steps: int = 4
    run_lock_ttl_seconds: int = Field(default=180, ge=1)
    worker_poll_seconds: int = Field(default=15, ge=1)
    worker_batch_size: int = Field(default=10, ge=1)
    worker_max_attempts: int = Field(default=5, ge=1)
    worker_settlement_poll_seconds: int = Field(default=120, ge=1)
    cors_origins: str = "http://localhost:5173"
    @property
    def checkpoint_dsn(self) -> str:
        return self.database_url.replace("+psycopg2", "", 1)

    opensearch_auth: str = "none"      # "none" locally, "sigv4" on AWS
settings = Settings()