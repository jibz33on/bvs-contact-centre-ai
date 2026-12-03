from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.integrations.db import DatabaseConfigError
from app.integrations.storage import StorageConfigError
from app.main import app
from app.routes import ready


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield TestClient(app)
    app.dependency_overrides.clear()


def set_dependencies(*, is_db_ready: bool, is_storage_ready: bool) -> None:
    app.dependency_overrides[ready.database_ready] = lambda: is_db_ready
    app.dependency_overrides[ready.storage_ready] = lambda: is_storage_ready


@pytest.mark.unit
def test_ready_returns_200_when_database_and_storage_are_reachable(
    client: TestClient,
) -> None:
    set_dependencies(is_db_ready=True, is_storage_ready=True)

    response = client.get("/api/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok", "storage": "ok"}


@pytest.mark.unit
def test_ready_returns_503_when_database_is_unreachable(client: TestClient) -> None:
    set_dependencies(is_db_ready=False, is_storage_ready=True)

    response = client.get("/api/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "database": "unavailable",
        "storage": "ok",
    }


@pytest.mark.unit
def test_ready_returns_503_when_storage_is_unreachable(client: TestClient) -> None:
    set_dependencies(is_db_ready=True, is_storage_ready=False)

    response = client.get("/api/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "database": "ok",
        "storage": "unavailable",
    }


@pytest.mark.unit
def test_database_ready_is_false_when_database_is_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_config_error() -> None:
        raise DatabaseConfigError("DB_HOST and DB_SECRET_ID must be set")

    monkeypatch.setattr(ready, "get_engine", raise_config_error)

    assert ready.database_ready() is False


@pytest.mark.unit
def test_storage_ready_is_false_when_storage_is_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_config_error() -> None:
        raise StorageConfigError("S3_DOCUMENT_BUCKET must be set")

    monkeypatch.setattr(ready, "get_document_storage", raise_config_error)

    assert ready.storage_ready() is False


@pytest.mark.unit
def test_health_does_not_depend_on_database_or_storage(client: TestClient) -> None:
    set_dependencies(is_db_ready=False, is_storage_ready=False)

    response = client.get("/api/health")

    assert response.status_code == 200
