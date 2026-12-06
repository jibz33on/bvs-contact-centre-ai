"""Open demo staff read APIs: the Documents list and the dashboard numbers.

Read-only and public (there is no staff login yet), so responses carry only what the
staff pages show: masked passport details, counts and fixed labels. Errors are fixed
messages, never database details.
"""

import logging
from functools import lru_cache
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query

from app.routes.tickets import limit_reads, prevent_caching
from app.staff.dashboard import (
    PERIODS,
    DashboardSource,
    PostgresDashboardSource,
    staff_dashboard,
)
from app.staff.documents import PostgresStaffDocuments, StaffDocuments, staff_list

router = APIRouter(
    prefix="/staff",
    tags=["staff"],
    dependencies=[Depends(prevent_caching), Depends(limit_reads)],
)
logger = logging.getLogger(__name__)


@lru_cache
def get_staff_documents() -> StaffDocuments:
    return PostgresStaffDocuments()


@lru_cache
def get_dashboard_source() -> DashboardSource:
    return PostgresDashboardSource()


def _unavailable(what: str) -> HTTPException:
    logger.warning("staff view failed view=%s reason=unavailable", what)
    return HTTPException(503, f"{what} are temporarily unavailable")


@router.get("/documents")
def list_documents(
    documents: Annotated[StaffDocuments, Depends(get_staff_documents)],
) -> list[dict[str, Any]]:
    try:
        rows = documents.list()
    except Exception:  # noqa: BLE001 - return only fixed, redacted database errors
        raise _unavailable("Documents") from None
    return staff_list(rows)


@router.get("/dashboard")
def dashboard(
    source: Annotated[DashboardSource, Depends(get_dashboard_source)],
    days: Annotated[int, Query()] = 7,
) -> dict[str, Any]:
    if days not in PERIODS:
        raise HTTPException(422, "days must be 7 or 30")
    try:
        return staff_dashboard(source, days)
    except Exception:  # noqa: BLE001 - return only fixed, redacted database errors
        raise _unavailable("Dashboard numbers") from None
