import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.integrations.db import DatabaseConfigError, get_engine, is_database_reachable

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


def database_ready() -> bool:
    try:
        engine = get_engine()
    except DatabaseConfigError as exc:
        logger.warning("Database not configured: %s", exc)
        return False
    return is_database_reachable(engine)


@router.get("/ready")
def ready(is_db_ready: bool = Depends(database_ready)) -> JSONResponse:
    """Readiness check: the API can reach its database (SELECT 1)."""
    if is_db_ready:
        return JSONResponse({"status": "ready", "database": "ok"})
    return JSONResponse(
        {"status": "not_ready", "database": "unavailable"}, status_code=503
    )
