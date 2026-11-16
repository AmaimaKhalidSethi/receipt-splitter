"""FastAPI application factory.

Written for FastAPI 0.162 / Starlette. Run locally with:
    uvicorn app.main:app --reload
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import health
from app.core.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="Receipt Splitter & Giveaway Box API",
        version=settings.app_version,
        # Interactive docs are a development convenience, not a production surface.
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )
    # Auth will use Bearer tokens (not cookies), so credentials are not allowed cross-origin.
    # That also removes the classic cookie-based CSRF vector.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )
    app.include_router(health.router, prefix="/api/v1")
    return app


app = create_app()
