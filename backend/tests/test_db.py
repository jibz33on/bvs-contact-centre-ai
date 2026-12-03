"""Unit tests for the database integration. No AWS calls and no real database."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import psycopg
import pytest
from botocore.exceptions import ClientError
from sqlalchemy import create_engine

from app.config import Settings
from app.integrations.db import (
    DatabaseConfigError,
    build_database_url,
    create_db_engine,
    fetch_credentials,
    is_database_reachable,
)

FAKE_PASSWORD = "fake-password-for-tests"


def make_secrets_client(secret: dict[str, Any] | str) -> MagicMock:
    client = MagicMock()
    secret_string = secret if isinstance(secret, str) else json.dumps(secret)
    client.get_secret_value.return_value = {"SecretString": secret_string}
    return client


def make_settings(tmp_path: Path, **overrides: Any) -> Settings:
    ca_bundle = tmp_path / "ca.pem"
    ca_bundle.write_text("test-ca")
    values: dict[str, Any] = {
        "db_host": "db.example.test",
        "db_name": "bvs_demo",
        "db_secret_id": "test-secret",
        "db_ssl_root_cert": ca_bundle,
        **overrides,
    }
    return Settings(_env_file=None, **values)


@pytest.mark.unit
def test_fetch_credentials_reads_username_and_password_from_secret() -> None:
    client = make_secrets_client({"username": "app", "password": FAKE_PASSWORD})

    credentials = fetch_credentials(client, "test-secret")

    client.get_secret_value.assert_called_once_with(SecretId="test-secret")
    assert credentials.username == "app"
    assert credentials.password == FAKE_PASSWORD


@pytest.mark.unit
def test_credentials_repr_hides_password() -> None:
    client = make_secrets_client({"username": "app", "password": FAKE_PASSWORD})

    credentials = fetch_credentials(client, "test-secret")

    assert FAKE_PASSWORD not in repr(credentials)


@pytest.mark.unit
@pytest.mark.parametrize(
    "secret", [{"username": "app"}, "not-json", {"password": FAKE_PASSWORD}]
)
def test_fetch_credentials_rejects_malformed_secret_without_leaking_it(
    secret: Any,
) -> None:
    client = make_secrets_client(secret)

    with pytest.raises(DatabaseConfigError) as exc_info:
        fetch_credentials(client, "test-secret")

    assert FAKE_PASSWORD not in str(exc_info.value)


@pytest.mark.unit
def test_database_url_enforces_verified_tls_and_has_no_credentials(
    tmp_path: Path,
) -> None:
    settings = make_settings(tmp_path)

    url = build_database_url(settings)

    assert url.drivername == "postgresql+psycopg"
    assert url.host == "db.example.test"
    assert url.database == "bvs_demo"
    assert url.query["sslmode"] == "verify-full"
    assert url.query["sslrootcert"] == str(settings.db_ssl_root_cert)
    assert url.username is None
    assert url.password is None


@pytest.mark.unit
@pytest.mark.parametrize("missing", ["db_host", "db_secret_id"])
def test_database_url_requires_host_and_secret(tmp_path: Path, missing: str) -> None:
    settings = make_settings(tmp_path, **{missing: ""})

    with pytest.raises(DatabaseConfigError):
        build_database_url(settings)


@pytest.mark.unit
def test_database_url_requires_ca_bundle(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, db_ssl_root_cert=tmp_path / "missing.pem")

    with pytest.raises(DatabaseConfigError, match="CA bundle"):
        build_database_url(settings)


@pytest.mark.unit
def test_engine_injects_secret_credentials_when_opening_a_connection(
    tmp_path: Path,
) -> None:
    client = make_secrets_client({"username": "app", "password": FAKE_PASSWORD})
    engine = create_db_engine(make_settings(tmp_path), client)

    # Stop at the driver: capture what it would be called with, never touch a network.
    with patch(
        "psycopg.connect", side_effect=psycopg.OperationalError("stop")
    ) as driver_connect:
        assert is_database_reachable(engine) is False

    connect_kwargs = driver_connect.call_args.kwargs
    assert connect_kwargs["user"] == "app"
    assert connect_kwargs["password"] == FAKE_PASSWORD
    assert connect_kwargs["sslmode"] == "verify-full"
    client.get_secret_value.assert_called_once_with(SecretId="test-secret")


@pytest.mark.unit
def test_is_database_reachable_true_when_select_1_succeeds() -> None:
    engine = create_engine("sqlite://")  # in-memory stand-in for a working database

    assert is_database_reachable(engine) is True


@pytest.mark.unit
def test_is_database_reachable_false_when_secrets_manager_fails(tmp_path: Path) -> None:
    client = MagicMock()
    client.get_secret_value.side_effect = ClientError(
        {"Error": {"Code": "AccessDeniedException", "Message": "denied"}},
        "GetSecretValue",
    )
    engine = create_db_engine(make_settings(tmp_path), client)

    assert is_database_reachable(engine) is False
