"""Open demo staff read APIs: the Documents list and the dashboard numbers.

Read-only and public (there is no staff login: a demo with sample passports only).
Images are fetched by upload id and position; storage keys are never sent. Errors are
fixed messages, never database or storage details.
"""

import logging
from functools import lru_cache
from typing import Annotated, Any, Protocol

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response

from app.documents.upload_gate import CONTENT_TYPES
from app.integrations.storage import get_document_storage
from app.routes.tickets import limit_reads, prevent_caching
from app.staff.dashboard import (
    PERIODS,
    DashboardSource,
    PostgresDashboardSource,
    staff_dashboard,
)
from app.staff.documents import PostgresStaffDocuments, StaffDocuments, staff_list

MAX_FILES = 10

router = APIRouter(
    prefix="/staff",
    tags=["staff"],
    dependencies=[Depends(prevent_caching), Depends(limit_reads)],
)
logger = logging.getLogger(__name__)


@lru_cache
def get_staff_documents() -> StaffDocuments:
    return PostgresStaffDocuments()


class ImageStorage(Protocol):
    def download(self, key: str) -> bytes: ...


def get_storage() -> ImageStorage:
    return get_document_storage()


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


@router.get("/documents/{document_id}/files/{index}")
def document_image(
    document_id: str,
    index: Annotated[int, Path(ge=0, lt=MAX_FILES)],
    documents: Annotated[StaffDocuments, Depends(get_staff_documents)],
    storage: Annotated[ImageStorage, Depends(get_storage)],
) -> Response:
    """The uploaded image itself, so staff can compare it with what the AI read."""
    try:
        stored = documents.image(document_id, index)
    except Exception:  # noqa: BLE001 - return only fixed, redacted database errors
        raise _unavailable("Document images") from None
    if stored is None:
        raise HTTPException(404, "No such document image")
    try:
        data = storage.download(stored.key)
    except Exception:  # noqa: BLE001 - return only fixed, redacted storage errors
        raise _unavailable("Document images") from None
    media_type = CONTENT_TYPES.get(stored.kind, "application/octet-stream")
    return Response(
        data,
        media_type=media_type,
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": "inline",
        },
    )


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
