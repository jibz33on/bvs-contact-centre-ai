"""Per-request request ID, timing, metrics and one access log line."""

import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from app.observability.logs import request_id_var
from app.observability.metrics import emit_metrics

logger = logging.getLogger("bvs.api")

REQUEST_ID_HEADER = "X-Request-ID"
VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")
# Docker polls this every 30s; logging/counting it would drown out real traffic.
UNOBSERVED_PATHS = frozenset({"/api/health"})


def _request_id(request: Request) -> str:
    """Reuse a well-formed incoming ID (e.g. from a proxy), otherwise create one."""
    incoming = request.headers.get(REQUEST_ID_HEADER, "")
    return incoming if VALID_REQUEST_ID.match(incoming) else uuid.uuid4().hex


def _route(request: Request) -> str:
    """The route pattern, e.g. /api/tickets/{ticket_id}: path values are swapped for their
    parameter names, so IDs and customer data never reach logs. Unknown paths -> "unmatched"."""
    if "route" not in request.scope:
        return "unmatched"
    names_by_value = {
        str(v): k for k, v in request.scope.get("path_params", {}).items()
    }
    segments = request.scope["path"].split("/")
    return "/".join(
        f"{{{names_by_value[s]}}}" if s in names_by_value else s for s in segments
    )


async def observe_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    token = request_id_var.set(_request_id(request))
    if request.url.path in UNOBSERVED_PATHS:
        try:
            response = await call_next(request)
            response.headers[REQUEST_ID_HEADER] = request_id_var.get()
            return response
        finally:
            request_id_var.reset(token)
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers[REQUEST_ID_HEADER] = request_id_var.get()
        return response
    except Exception:
        logger.exception(
            "Unhandled error", extra={"fields": {"route": _route(request)}}
        )
        raise
    finally:
        latency_ms = round((time.perf_counter() - started) * 1000)
        logger.info(
            "request",
            extra={
                "fields": {
                    "method": request.method,
                    "route": _route(request),
                    "status": status,
                    "latency_ms": latency_ms,
                }
            },
        )
        emit_metrics(
            {
                "ApiRequests": (1, "Count"),
                "ApiLatency": (latency_ms, "Milliseconds"),
                "ApiErrors": (1 if status >= 500 else 0, "Count"),
            }
        )
        request_id_var.reset(token)
