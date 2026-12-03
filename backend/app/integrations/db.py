"""PostgreSQL (Amazon RDS) connection management.

The only place the app talks to the database. Credentials come from AWS Secrets Manager
and are fetched each time the pool opens a new connection, so the password is never stored
in config, the connection URL or logs, and RDS's automatic password rotation keeps working.
"""

import json
import logging
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Protocol

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import URL, Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT_SECONDS = 5
POOL_SIZE = 5


class DatabaseConfigError(RuntimeError):
    """The database settings are missing or incomplete."""


class SecretsClient(Protocol):
    def get_secret_value(self, *, SecretId: str) -> dict[str, Any]: ...


@dataclass(frozen=True)
class DbCredentials:
    username: str
    password: str = field(repr=False)  # keep the password out of reprs and logs


def fetch_credentials(client: SecretsClient, secret_id: str) -> DbCredentials:
    """Read the username/password JSON that RDS stores in Secrets Manager."""
    response = client.get_secret_value(SecretId=secret_id)
    try:
        secret = json.loads(response["SecretString"])
        return DbCredentials(username=secret["username"], password=secret["password"])
    except (KeyError, TypeError, ValueError) as exc:
        # Never include the secret's content in the error.
        raise DatabaseConfigError(
            "Database secret is missing username or password"
        ) from exc


def build_database_url(settings: Settings) -> URL:
    """Connection URL without any credentials, enforcing verified TLS."""
    if not settings.db_host or not settings.db_secret_id:
        raise DatabaseConfigError("DB_HOST and DB_SECRET_ID must be set")
    if not settings.db_ssl_root_cert.is_file():
        raise DatabaseConfigError(
            f"RDS CA bundle not found at {settings.db_ssl_root_cert}"
        )
    return URL.create(
        "postgresql+psycopg",
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        query={
            "sslmode": "verify-full",
            "sslrootcert": str(settings.db_ssl_root_cert),
            "connect_timeout": str(CONNECT_TIMEOUT_SECONDS),
        },
    )


def create_db_engine(settings: Settings, secrets_client: SecretsClient) -> Engine:
    engine = create_engine(
        build_database_url(settings),
        pool_size=POOL_SIZE,
        pool_pre_ping=True,
        hide_parameters=True,  # keep query values out of error messages and logs
    )

    @event.listens_for(engine, "do_connect")
    def _inject_credentials(
        dialect: Any, conn_rec: Any, cargs: Any, cparams: dict[str, Any]
    ) -> None:
        credentials = fetch_credentials(secrets_client, settings.db_secret_id)
        cparams["user"] = credentials.username
        cparams["password"] = credentials.password

    return engine


@lru_cache
def get_engine() -> Engine:
    """The app-wide engine, created on first use so startup never depends on AWS."""
    settings = get_settings()
    secrets_client = boto3.client("secretsmanager", region_name=settings.aws_region)
    return create_db_engine(settings, secrets_client)


def is_database_reachable(engine: Engine) -> bool:
    """Run SELECT 1. Logs the failure type only, never connection details or credentials."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, BotoCoreError, ClientError, DatabaseConfigError) as exc:
        logger.warning("Database readiness check failed: %s", type(exc).__name__)
        return False
    return True
