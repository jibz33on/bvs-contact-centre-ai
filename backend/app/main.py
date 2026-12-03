"""FastAPI application entry point."""

from fastapi import FastAPI

from app.config import get_settings
from app.routes import health, ready

API_PREFIX = "/api"


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name)
    app.include_router(health.router, prefix=API_PREFIX)
    app.include_router(ready.router, prefix=API_PREFIX)
    return app


app = create_app()
