"""FastAPI application factory.

    uvicorn app.main:app --reload            # local
    uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1   # Render (see Dockerfile)

One worker on purpose: the free tier has 512 MB RAM, and the in-process OCR queue and rate
limiter assume a single process.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from PIL import Image

from app.api.v1 import giveaway, health, receipts, splits
from app.core.auth import JwtVerifier, TokenVerifier
from app.core.config import Settings, get_settings
from app.core.errors import AppError, error_body, install_error_handlers
from app.core.middleware import (
    BodySizeLimitMiddleware,
    RequireBearerMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.ratelimit import SlidingWindowLimiter
from app.repositories.postgres import Repository, make_pool
from app.services.financial_engine import (
    FinancialError,
    InvalidAmountError,
    InvalidParticipantCountError,
    ReceiptTotalError,
    UnsupportedCurrencyError,
)
from app.services.ocr import OCREngine, TesseractEngine
from app.services.ocr_jobs import OcrJobService

log = logging.getLogger("app")
UPLOAD_PATH = "/api/v1/receipts/upload"
MULTIPART_OVERHEAD = 128 * 1024
MAX_JSON_BYTES = 64 * 1024

# Fixed, input-free messages: never reflect what the client sent back at them.
_FINANCIAL_ERRORS: dict[type[FinancialError], tuple[str, str]] = {
    InvalidAmountError: (
        "invalid_amount",
        "Amounts must be non-negative decimals within the currency's decimal places.",
    ),
    UnsupportedCurrencyError: ("unsupported_currency", "This currency is not supported."),
    InvalidParticipantCountError: (
        "invalid_participants",
        "Participants must be between 1 and 1000.",
    ),
    ReceiptTotalError: (
        "invalid_receipt_total",
        "The receipt components do not form a valid total.",
    ),
}


def create_app(
    settings: Settings | None = None,
    *,
    verifier: TokenVerifier | None = None,
    engine: OCREngine | None = None,
    repo: Repository | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    # Belt and braces: Pillow itself refuses (and warns above half of) this many pixels.
    Image.MAX_IMAGE_PIXELS = settings.upload_max_pixels

    pool = None
    if repo is None and settings.database_url is not None:
        pool = make_pool(settings.database_url.get_secret_value(), settings.db_pool_max)
        repo = Repository(pool)
    if verifier is None and settings.supabase_url:
        secret = (
            settings.supabase_jwt_secret.get_secret_value()
            if settings.supabase_jwt_secret
            else None
        )
        verifier = JwtVerifier.for_supabase(
            settings.supabase_url, settings.supabase_jwt_audience, secret
        )
    jobs = OcrJobService(
        engine or TesseractEngine(),
        timeout_s=settings.ocr_timeout_s,
        max_pending_global=settings.ocr_max_pending_global,
        max_pending_per_user=settings.ocr_max_pending_per_user,
        ttl_s=settings.ocr_job_ttl_s,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if pool is not None:
            pool.open(wait=False)  # do not block startup if the DB is waking up (Supabase pauses)
        yield
        jobs.shutdown()
        if pool is not None:
            pool.close()

    app = FastAPI(
        title="Receipt Splitter & Giveaway Box API",
        version=settings.app_version,
        lifespan=lifespan,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )
    app.state.settings, app.state.verifier, app.state.repo = settings, verifier, repo
    app.state.jobs, app.state.limiter = jobs, SlidingWindowLimiter()

    install_error_handlers(app)

    @app.exception_handler(FinancialError)
    async def _financial(_: Request, exc: FinancialError) -> JSONResponse:
        known = next((v for t, v in _FINANCIAL_ERRORS.items() if isinstance(exc, t)), None)
        if known is None:  # InvariantViolation etc.: our bug, not the user's
            log.error("financial invariant failure", exc_info=exc)
            return JSONResponse(error_body("internal_error", "Something went wrong."), 500)
        return JSONResponse(error_body(*known), 422)

    def limit_for_path(path: str) -> int:
        return (
            settings.max_upload_bytes + MULTIPART_OVERHEAD
            if path == UPLOAD_PATH
            else MAX_JSON_BYTES
        )

    # Last added = outermost. CORS must wrap everything so even 413/429 errors carry CORS headers.
    # Order (outermost first): CORS, security headers, body size, auth presence, app.
    # Size runs before the auth check so oversize bodies get 413 even without credentials.
    app.add_middleware(RequireBearerMiddleware, paths=frozenset({UPLOAD_PATH}))
    app.add_middleware(BodySizeLimitMiddleware, limit_for_path=limit_for_path)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=False,  # Bearer tokens, not cookies: no cookie-based CSRF surface
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
        expose_headers=["Location", "Retry-After"],
    )
    for router in (health.router, receipts.router, splits.router, giveaway.router):
        app.include_router(router, prefix="/api/v1")
    return app


__all__ = ["AppError", "app", "create_app"]
app = create_app()
