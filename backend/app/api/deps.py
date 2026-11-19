"""Shared FastAPI dependencies: app state accessors, client IP, rate limiting."""

import uuid
from typing import Annotated

from fastapi import Depends, Header, Request

from app.core.auth import UserId
from app.core.config import Settings
from app.core.errors import AppError
from app.core.ratelimit import SlidingWindowLimiter
from app.repositories.postgres import Repository
from app.services.ocr_jobs import OcrJobService


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_repo(request: Request) -> Repository:
    repo: Repository | None = request.app.state.repo
    if repo is None:
        raise AppError(503, "db_unavailable", "The database is not configured.")
    return repo


def get_jobs(request: Request) -> OcrJobService:
    jobs: OcrJobService = request.app.state.jobs
    return jobs


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
RepoDep = Annotated[Repository, Depends(get_repo)]
JobsDep = Annotated[OcrJobService, Depends(get_jobs)]
IdempotencyKey = Annotated[uuid.UUID, Header(alias="Idempotency-Key")]


def client_ip(request: Request, trusted_hops: int) -> str:
    """Client IP. X-Forwarded-For is honoured only for the configured number of trusted proxies;
    otherwise any client could spoof it to dodge rate limits."""
    if trusted_hops > 0:
        parts = [
            p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()
        ]
        if len(parts) >= trusted_hops:
            return parts[-trusted_hops]
    return request.client.host if request.client else "unknown"


def _enforce(request: Request, key: str, limit: int) -> None:
    limiter: SlidingWindowLimiter = request.app.state.limiter
    retry = limiter.check(key, limit, 60.0)
    if retry is not None:
        raise AppError(
            429,
            "rate_limited",
            "Too many requests. Please slow down.",
            headers={"Retry-After": str(max(1, int(retry + 0.999)))},
        )


def limit_upload(request: Request, user: UserId, settings: SettingsDep) -> None:
    _enforce(request, f"upload:{user}", settings.rate_limit_upload_per_min)


def limit_api(request: Request, user: UserId, settings: SettingsDep) -> None:
    _enforce(request, f"api:{user}", settings.rate_limit_api_per_min)


def limit_calculate(request: Request, settings: SettingsDep) -> None:
    _enforce(
        request,
        f"calc:{client_ip(request, settings.trusted_proxy_hops)}",
        settings.rate_limit_calc_per_min,
    )


UploadLimit = Depends(limit_upload)
ApiLimit = Depends(limit_api)
CalcLimit = Depends(limit_calculate)
