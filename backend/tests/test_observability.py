"""Unit tests for JSON logging, EMF metrics and request observation. No AWS calls."""

import json
import logging
from collections.abc import Iterator
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.observability.logs import CloudWatchLogsHandler, JsonFormatter, request_id_var
from app.observability.metrics import NAMESPACE, emit_metrics


def make_record(message: str = "hello", **attrs: Any) -> logging.LogRecord:
    record = logging.LogRecord("test", logging.INFO, __file__, 1, message, None, None)
    for key, value in attrs.items():
        setattr(record, key, value)
    return record


def emf_lines(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    return [r.emf for r in caplog.records if hasattr(r, "emf")]


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.mark.unit
def test_json_formatter_includes_request_id_and_fields() -> None:
    token = request_id_var.set("req-12345678")
    try:
        line = json.loads(
            JsonFormatter().format(make_record(fields={"route": "/api/x"}))
        )
    finally:
        request_id_var.reset(token)

    assert line["message"] == "hello"
    assert line["level"] == "INFO"
    assert line["request_id"] == "req-12345678"
    assert line["route"] == "/api/x"


@pytest.mark.unit
def test_json_formatter_redacts_secret_looking_fields() -> None:
    record = make_record(fields={"db_password": "p", "api_token": "t", "model": "nova"})

    line = json.loads(JsonFormatter().format(record))

    assert line["db_password"] == "[REDACTED]"
    assert line["api_token"] == "[REDACTED]"
    assert line["model"] == "nova"


@pytest.mark.unit
def test_emit_metrics_writes_embedded_metric_format(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="bvs.metrics"):
        emit_metrics(
            {"ModelLatency": (250, "Milliseconds")}, dimensions={"ModelId": "nova"}
        )

    [emf] = emf_lines(caplog)
    definition = emf["_aws"]["CloudWatchMetrics"][0]
    assert definition["Namespace"] == NAMESPACE
    assert definition["Dimensions"] == [["ModelId"]]
    assert definition["Metrics"] == [{"Name": "ModelLatency", "Unit": "Milliseconds"}]
    assert emf["ModelId"] == "nova"
    assert emf["ModelLatency"] == 250


@pytest.mark.unit
def test_metric_line_keeps_emf_at_top_level_with_request_id() -> None:
    emf = {"_aws": {"CloudWatchMetrics": []}, "ApiRequests": 1}

    line = json.loads(JsonFormatter().format(make_record("metrics", emf=emf)))

    assert line["_aws"] == {"CloudWatchMetrics": []}
    assert line["ApiRequests"] == 1
    assert "request_id" in line


@pytest.mark.unit
def test_cloudwatch_handler_sends_queued_lines_in_time_order() -> None:
    logs_client = MagicMock()
    handler = CloudWatchLogsHandler(logs_client, "/test/group", "test-stream")
    handler.setFormatter(JsonFormatter())
    later, earlier = make_record("second"), make_record("first")
    later.created, earlier.created = 2000.0, 1000.0

    handler.emit(later)
    handler.emit(earlier)
    handler.close()

    logs_client.create_log_stream.assert_called_once_with(
        logGroupName="/test/group", logStreamName="test-stream"
    )
    sent = [
        e
        for call in logs_client.put_log_events.call_args_list
        for e in call.kwargs["logEvents"]
    ]
    assert [json.loads(e["message"])["message"] for e in sent] == ["first", "second"]


@pytest.mark.unit
def test_cloudwatch_handler_survives_send_failures() -> None:
    logs_client = MagicMock()
    logs_client.put_log_events.side_effect = RuntimeError("network down")
    handler = CloudWatchLogsHandler(logs_client, "/test/group", "test-stream")
    handler.setFormatter(JsonFormatter())

    handler.emit(make_record())
    handler.close()  # must not raise


@pytest.mark.unit
def test_request_gets_request_id_header_and_api_metrics(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    app.dependency_overrides[_ready_dependency()] = lambda: True
    app.dependency_overrides[_storage_dependency()] = lambda: True
    with caplog.at_level(logging.INFO):
        response = client.get("/api/ready")

    assert len(response.headers["X-Request-ID"]) == 32
    [emf] = emf_lines(caplog)
    assert emf["ApiRequests"] == 1
    assert emf["ApiErrors"] == 0
    assert emf["ApiLatency"] >= 0
    [access] = [r for r in caplog.records if r.getMessage() == "request"]
    assert access.fields["route"] == "/api/ready"
    assert access.fields["status"] == 200


@pytest.mark.unit
def test_health_checks_are_not_logged_or_counted(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        response = client.get("/api/health")

    assert response.status_code == 200
    assert len(response.headers["X-Request-ID"]) == 32
    assert emf_lines(caplog) == []
    assert [r for r in caplog.records if r.getMessage() == "request"] == []


@pytest.mark.unit
def test_well_formed_incoming_request_id_is_reused(client: TestClient) -> None:
    response = client.get("/api/health", headers={"X-Request-ID": "abc-123-from-proxy"})

    assert response.headers["X-Request-ID"] == "abc-123-from-proxy"


@pytest.mark.unit
def test_malformed_incoming_request_id_is_replaced(client: TestClient) -> None:
    response = client.get(
        "/api/health", headers={"X-Request-ID": "bad id\nwith newline"}
    )

    assert response.headers["X-Request-ID"] != "bad id\nwith newline"
    assert len(response.headers["X-Request-ID"]) == 32


@pytest.mark.unit
def test_server_error_counts_as_api_error(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    app.dependency_overrides[_ready_dependency()] = _raise_runtime_error
    error_client = TestClient(app, raise_server_exceptions=False)

    with caplog.at_level(logging.INFO):
        response = error_client.get("/api/ready")

    assert response.status_code == 500
    assert emf_lines(caplog)[-1]["ApiErrors"] == 1


@pytest.mark.unit
def test_unknown_route_is_logged_as_unmatched(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        client.get("/api/does-not-exist/12345")

    [access] = [r for r in caplog.records if r.getMessage() == "request"]
    assert access.fields["route"] == "unmatched"
    assert access.fields["status"] == 404


def _ready_dependency() -> Any:
    from app.routes import ready

    return ready.database_ready


def _storage_dependency() -> Any:
    from app.routes import ready

    return ready.storage_ready


def _raise_runtime_error() -> bool:
    raise RuntimeError("boom")


@pytest.mark.unit
def test_route_replaces_path_values_with_parameter_names() -> None:
    from starlette.requests import Request as StarletteRequest

    from app.observability.middleware import _route

    request = StarletteRequest(
        {
            "type": "http",
            "path": "/api/tickets/123/documents/abc",
            "path_params": {"ticket_id": "123", "doc_id": "abc"},
            "route": object(),
            "headers": [],
        }
    )

    assert _route(request) == "/api/tickets/{ticket_id}/documents/{doc_id}"
