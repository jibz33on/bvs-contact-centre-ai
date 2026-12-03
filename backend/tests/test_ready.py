from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.integrations.db import DatabaseConfigError
from app.main import app
from app.routes import ready


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.mark.unit
def test_ready_returns_200_when_database_is_reachable(client: TestClient) -> None:
    app.dependency_overrides[ready.database_ready] = lambda: True

    response = client.get("/api/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok"}


@pytest.mark.unit
def test_ready_returns_503_when_database_is_unreachable(client: TestClient) -> None:
    app.dependency_overrides[ready.database_ready] = lambda: False

    response = client.get("/api/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "database": "unavailable"}


@pytest.mark.unit
def test_database_ready_is_false_when_database_is_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_config_error() -> None:
        raise DatabaseConfigError("DB_HOST and DB_SECRET_ID must be set")

    monkeypatch.setattr(ready, "get_engine", raise_config_error)

    assert ready.database_ready() is False


@pytest.mark.unit
def test_health_does_not_depend_on_database(client: TestClient) -> None:
    app.dependency_overrides[ready.database_ready] = lambda: False

    response = client.get("/api/health")

    assert response.status_code == 200
