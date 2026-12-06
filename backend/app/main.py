"""FastAPI application entry point."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.observability.logs import setup_logging
from app.observability.middleware import observe_requests
from app.routes import chat, documents, health, ready, staff, tickets

API_PREFIX = "/api"

logger = logging.getLogger("bvs.app")


def create_app() -> FastAPI:
    settings = get_settings()
    cloudwatch = setup_logging(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info("Application started", extra={"fields": {"env": settings.app_env}})
        yield
        logger.info("Application stopping")
        if cloudwatch is not None:
            cloudwatch.close()  # send any queued log lines before exit

    app = FastAPI(title=settings.app_name, lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        if request.url.path.startswith(f"{API_PREFIX}/tickets"):
            return JSONResponse(
                status_code=422, content={"detail": "Invalid ticket request"}
            )
        if request.url.path.startswith(f"{API_PREFIX}/documents"):
            # Never echo form values (file bytes, names) back in an error.
            return JSONResponse(
                status_code=422, content={"detail": "Invalid upload request"}
            )
        return await request_validation_exception_handler(request, exc)

    app.middleware("http")(observe_requests)
    app.include_router(health.router, prefix=API_PREFIX)
    app.include_router(ready.router, prefix=API_PREFIX)
    app.include_router(chat.router, prefix=API_PREFIX)
    app.include_router(tickets.router, prefix=API_PREFIX)
    app.include_router(documents.router, prefix=API_PREFIX)
    app.include_router(staff.router, prefix=API_PREFIX)
    return app


app = create_app()
