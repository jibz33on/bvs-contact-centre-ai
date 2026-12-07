"""Measure Nova attempts and fallbacks using fixed, customer-free dimensions."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal

from botocore.exceptions import ClientError, ConnectTimeoutError, ReadTimeoutError

from app.observability.metrics import emit_safely

AiFeature = Literal["chat-understanding", "chat-reply", "passport-reading"]
FailureReason = Literal["timeout", "throttled", "bad_answer", "error"]


def _failure_reason(error: Exception) -> FailureReason:
    if isinstance(error, (TimeoutError, ConnectTimeoutError, ReadTimeoutError)):
        return "timeout"
    if isinstance(error, ClientError):
        code = error.response.get("Error", {}).get("Code")
        if code in (
            "ModelTimeoutException",
            "RequestTimeout",
            "RequestTimeoutException",
        ):
            return "timeout"
        if code in (
            "ThrottlingException",
            "Throttling",
            "TooManyRequestsException",
        ) or (error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 429):
            return "throttled"
    return "error"


def ai_failure(feature: AiFeature, reason: FailureReason) -> None:
    emit_safely({"AiFailures": (1, "Count")}, {"Feature": feature, "Reason": reason})


def ai_fallback(feature: AiFeature) -> None:
    emit_safely({"AiFallbacks": (1, "Count")}, {"Feature": feature})


@contextmanager
def observe_ai_call(feature: AiFeature | None) -> Iterator[None]:
    if feature is None:
        yield
        return
    started = time.perf_counter()
    try:
        try:
            yield
        finally:
            latency_ms = (time.perf_counter() - started) * 1000
            emit_safely(
                {"AiCalls": (1, "Count"), "AiLatency": (latency_ms, "Milliseconds")},
                {"Feature": feature},
            )
    except Exception as error:
        ai_failure(feature, _failure_reason(error))
        raise
