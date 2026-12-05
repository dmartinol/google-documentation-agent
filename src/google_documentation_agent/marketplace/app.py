"""FastAPI application for the Google Marketplace Handler."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from google_documentation_agent.config import get_settings
from google_documentation_agent.db import close_database, init_database
from google_documentation_agent.dcr import get_dcr_service
from google_documentation_agent.marketplace.router import router
from google_documentation_agent.security import (
    RequestBodyLimitMiddleware,
    SecurityHeadersMiddleware,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize and dispose handler resources."""
    await init_database()
    get_dcr_service()
    try:
        yield
    finally:
        await close_database()


def create_app() -> FastAPI:
    """Create the focused Marketplace Handler application."""
    settings = get_settings()
    app = FastAPI(
        title="Google Marketplace Handler",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.debug else None,
        redoc_url=None,
    )
    app.include_router(router)
    app.add_middleware(RequestBodyLimitMiddleware, max_bytes=1024 * 1024)
    app.add_middleware(SecurityHeadersMiddleware)
    return app
