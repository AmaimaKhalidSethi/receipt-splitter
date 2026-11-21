"""Liveness endpoint. Used by Render health checks and by the frontend's wake-up ping.

Deliberately reveals only status and version: no environment, hostnames or dependency details.
"""

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.deps import CalcLimit, RepoDep, SettingsDep

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    version: str


@router.get("/health", response_model=HealthResponse)
def health(settings: SettingsDep) -> HealthResponse:
    return HealthResponse(status="ok", version=settings.app_version)


@router.get("/health/ready", response_model=HealthResponse, dependencies=[CalcLimit])
def ready(settings: SettingsDep, repo: RepoDep) -> HealthResponse:
    """Readiness: also checks the database (503 if it is down or paused). Rate limited per IP.

    A scheduled job pings this so a free Supabase project sees regular activity.
    """
    repo.ping()
    return HealthResponse(status="ok", version=settings.app_version)
