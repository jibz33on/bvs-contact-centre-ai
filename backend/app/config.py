"""Application settings, loaded from environment variables (and an optional .env file)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
# backend/.env, resolved from this file so it loads no matter which folder the app starts from.
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore", frozen=True
    )

    app_name: str = "BVS Contact Centre API"
    app_env: str = "local"
    log_level: str = "INFO"

    aws_region: str = "us-east-1"

    # PostgreSQL on RDS. The username and password are never configured here:
    # they are read from AWS Secrets Manager (db_secret_id) at connection time.
    db_host: str = ""
    db_port: int = 5432
    db_name: str = "bvs_demo"
    db_secret_id: str = ""
    db_ssl_root_cert: Path = BACKEND_DIR / "certs" / "rds-global-bundle.pem"

    # Private S3 bucket for uploaded customer documents.
    s3_document_bucket: str = ""

    # Amazon Bedrock models (Converse API). The fallback is used when the primary is throttled
    # or unavailable; Nova Pro allows only 13 requests/minute on this account.
    bedrock_model_primary: str = "amazon.nova-pro-v1:0"
    bedrock_model_fallback: str = "amazon.nova-lite-v1:0"

    # Customer chat. Sessions live in memory: idle ones are forgotten after the TTL, and the
    # newest `chat_history_turns` turns (customer message + reply) are kept for the model.
    chat_session_ttl_seconds: int = 1800
    chat_max_sessions: int = 1000
    chat_history_turns: int = 10
    chat_rate_limit_per_minute: int = 20
    chat_nova_enabled: bool = True
    chat_understanding_model: str = "amazon.nova-lite-v1:0"
    chat_understanding_timeout_seconds: int = Field(default=5, ge=1)
    chat_understanding_history_messages: int = Field(default=6, ge=0)
    # Stage 4: Nova Pro rewords the decided reply; a failed fact check uses the template.
    chat_reply_enabled: bool = True
    chat_reply_model: str = "amazon.nova-pro-v1:0"
    chat_reply_fallback_model: str = "amazon.nova-lite-v1:0"
    chat_reply_timeout_seconds: int = Field(default=5, ge=1)
    chat_reply_history_messages: int = Field(default=6, ge=0)

    # Passport check after upload: Nova Pro reads (one attempt, hard deadline), the rules
    # decide. Off, or past the deadline, the upload is simply "received" for staff.
    document_check_enabled: bool = True
    document_check_model: str = "amazon.nova-pro-v1:0"
    document_check_timeout_seconds: int = Field(default=20, ge=1)

    # Optional local n8n acknowledgement delivery. Empty URL disables sending.
    n8n_ack_webhook_url: str = ""
    # Optional n8n "ticket resolved" email. Empty URL disables sending.
    n8n_status_webhook_url: str = ""
    n8n_webhook_secret: SecretStr = SecretStr("")

    # CloudWatch: JSON logs (and metrics embedded in them) are shipped to this log group when enabled.
    cloudwatch_enabled: bool = False
    cloudwatch_log_group: str = "/bvs-demo/app"


@lru_cache
def get_settings() -> Settings:
    return Settings()
