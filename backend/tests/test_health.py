import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.mark.unit
def test_health_returns_200_and_ok_status() -> None:
    # Arrange
    client = TestClient(app)

    # Act
    response = client.get("/api/health")

    # Assert
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
