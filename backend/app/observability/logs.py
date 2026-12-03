"""Structured JSON logging, shipped to CloudWatch Logs.

Every log line is one JSON object with the current request ID, so an API request and the
model calls it made can be found together. Lines always go to stdout; when CLOUDWATCH_ENABLED
is true they are also sent to the CloudWatch log group in the background.
"""

import json
import logging
import queue
import socket
import sys
import threading
import time
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any, Protocol

import boto3

from app.config import Settings

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

SENSITIVE_KEY_PARTS = ("password", "secret", "token", "authorization", "credential")
FLUSH_INTERVAL_SECONDS = 2.0
MAX_BATCH_EVENTS = 500
MAX_EVENT_CHARS = 200_000  # CloudWatch's limit is 256 KB per event
QUIET_LOGGERS = ("botocore", "boto3", "urllib3", "s3transfer")


class LogsClient(Protocol):
    def create_log_stream(self, **kwargs: Any) -> dict[str, Any]: ...
    def put_log_events(self, **kwargs: Any) -> dict[str, Any]: ...


def _redact(fields: dict[str, Any]) -> dict[str, Any]:
    """Backstop: drop any field whose name looks like it holds a secret."""
    return {
        key: "[REDACTED]"
        if any(part in key.lower() for part in SENSITIVE_KEY_PARTS)
        else value
        for key, value in fields.items()
    }


class JsonFormatter(logging.Formatter):
    """One JSON object per line. Extra fields come only from `extra={"fields": {...}}`."""

    def format(self, record: logging.LogRecord) -> str:
        emf: dict[str, Any] | None = getattr(record, "emf", None)
        base = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_var.get(),
        }
        if emf is not None:  # metric line: keep the EMF structure at the top level
            return json.dumps({**emf, **base}, default=str)
        line = {
            **base,
            "message": record.getMessage(),
            **_redact(getattr(record, "fields", {})),
        }
        if record.exc_info:
            line["error_type"] = (
                record.exc_info[0].__name__ if record.exc_info[0] else None
            )
            line["traceback"] = self.formatException(record.exc_info)
        return json.dumps(line, default=str)[:MAX_EVENT_CHARS]


class CloudWatchLogsHandler(logging.Handler):
    """Queues log lines and sends them to CloudWatch Logs in batches from a background thread."""

    def __init__(self, client: LogsClient, log_group: str, stream_name: str) -> None:
        super().__init__()
        self._client = client
        self._log_group = log_group
        self._stream = stream_name
        self._queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self._stop = threading.Event()
        self._client.create_log_stream(
            logGroupName=log_group, logStreamName=stream_name
        )
        self._thread = threading.Thread(
            target=self._run, name="cloudwatch-logs", daemon=True
        )
        self._thread.start()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = self.format(record)
        except Exception:  # noqa: BLE001 - a bad log line must never break the app
            self.handleError(record)
            return
        self._queue.put({"timestamp": int(record.created * 1000), "message": message})

    def flush(self) -> None:
        events = self._drain()
        while events:
            batch, events = events[:MAX_BATCH_EVENTS], events[MAX_BATCH_EVENTS:]
            self._send(batch)

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)
        self.flush()
        super().close()

    def _run(self) -> None:
        while not self._stop.wait(FLUSH_INTERVAL_SECONDS):
            self.flush()

    def _drain(self) -> list[dict[str, Any]]:
        events = []
        while True:
            try:
                events.append(self._queue.get_nowait())
            except queue.Empty:
                return sorted(events, key=lambda event: event["timestamp"])

    def _send(self, batch: list[dict[str, Any]]) -> None:
        try:
            self._client.put_log_events(
                logGroupName=self._log_group,
                logStreamName=self._stream,
                logEvents=batch,
            )
        except Exception as exc:  # noqa: BLE001 - never crash or recurse into logging
            print(
                f"CloudWatch log shipping failed: {type(exc).__name__}", file=sys.stderr
            )


def _stream_name(settings: Settings) -> str:
    started = time.strftime("%Y-%m-%d-%H%M%S", time.gmtime())
    return f"{settings.app_env}/{socket.gethostname()}/{started}-{uuid.uuid4().hex[:6]}"


def setup_logging(settings: Settings) -> CloudWatchLogsHandler | None:
    """Configure the root logger. Returns the CloudWatch handler (if enabled) so it can be closed."""
    formatter = JsonFormatter()
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    handlers: list[logging.Handler] = [console]

    cloudwatch: CloudWatchLogsHandler | None = None
    if settings.cloudwatch_enabled:
        try:
            client = boto3.client("logs", region_name=settings.aws_region)
            cloudwatch = CloudWatchLogsHandler(
                client, settings.cloudwatch_log_group, _stream_name(settings)
            )
            cloudwatch.setFormatter(formatter)
            handlers.append(cloudwatch)
        except Exception as exc:  # noqa: BLE001 - the app must start even if CloudWatch is down
            print(f"CloudWatch logging disabled: {type(exc).__name__}", file=sys.stderr)

    root = logging.getLogger()
    root.handlers = handlers
    root.setLevel(settings.log_level)
    for name in QUIET_LOGGERS:  # their debug logs can include request signatures
        logging.getLogger(name).setLevel(logging.WARNING)
    return cloudwatch
