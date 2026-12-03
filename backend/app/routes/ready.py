import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.integrations.db import DatabaseConfigError, get_engine, is_database_reachable
from app.integrations.storage import StorageConfigError, get_document_storage

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


def database_ready() -> bool:
    try:
        engine = get_engine()
    except DatabaseConfigError as exc:
        logger.warning("Database not configured: %s", exc)
        return False
    return is_database_reachable(engine)


def storage_ready() -> bool:
    try:
        storage = get_document_storage()
    except StorageConfigError as exc:
        logger.warning("Storage not configured: %s", exc)
        return False
    return storage.is_reachable()


def _state(is_ok: bool) -> str:
    return "ok" if is_ok else "unavailable"


@router.get("/ready")
def ready(
    is_db_ready: bool = Depends(database_ready),
    is_storage_ready: bool = Depends(storage_ready),
) -> JSONResponse:
    """Readiness check: the API can reach its database (SELECT 1) and S3 bucket."""
    is_ready = is_db_ready and is_storage_ready
    body = {
        "status": "ready" if is_ready else "not_ready",
        "database": _state(is_db_ready),
        "storage": _state(is_storage_ready),
    }
    return JSONResponse(body, status_code=200 if is_ready else 503)
