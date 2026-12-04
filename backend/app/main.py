"""FastAPI application entry point."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import get_settings
from app.observability.logs import setup_logging
from app.observability.middleware import observe_requests
from app.routes import chat, health, ready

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
    app.middleware("http")(observe_requests)
    app.include_router(health.router, prefix=API_PREFIX)
    app.include_router(ready.router, prefix=API_PREFIX)
    app.include_router(chat.router, prefix=API_PREFIX)
    return app


app = create_app()
