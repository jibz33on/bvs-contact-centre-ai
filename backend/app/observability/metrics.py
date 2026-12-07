"""Custom CloudWatch metrics, written as Embedded Metric Format (EMF) log lines.

The app never calls the CloudWatch metrics API: it writes a specially shaped JSON log line,
and CloudWatch turns it into a metric when the line reaches the log group. Dimensions are
kept to model IDs and fixed labels, never request IDs or customer data.
"""

import logging
import time
from contextlib import suppress

NAMESPACE = "BVSDemo"

metrics_logger = logging.getLogger("bvs.metrics")


def emit_metrics(
    values: dict[str, tuple[float, str]], dimensions: dict[str, str] | None = None
) -> None:
    """Emit one EMF line. `values` maps metric name -> (value, unit), e.g. {"ApiLatency": (12, "Milliseconds")}."""
    dims = dimensions or {}
    emf = {
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [
                {
                    "Namespace": NAMESPACE,
                    "Dimensions": [list(dims)],
                    "Metrics": [
                        {"Name": name, "Unit": unit}
                        for name, (_, unit) in values.items()
                    ],
                }
            ],
        },
        **dims,
        **{name: value for name, (value, _) in values.items()},
    }
    metrics_logger.info("metrics", extra={"emf": emf})


def emit_safely(
    values: dict[str, tuple[float, str]], dimensions: dict[str, str] | None = None
) -> None:
    """Keep instrumentation failures out of customer traffic."""
    try:
        emit_metrics(values, dimensions)
    except Exception:  # noqa: BLE001 - instrumentation must not break requests
        with suppress(Exception):
            metrics_logger.warning("metric emission failed")
