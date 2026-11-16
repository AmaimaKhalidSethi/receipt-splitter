"""Liveness endpoint. Used by Render health checks and by the frontend's wake-up ping.

Deliberately reveals only status and version: no environment, hostnames or dependency details.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.config import Settings, get_settings

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    version: str


@router.get("/health", response_model=HealthResponse)
def health(settings: Settings = Depends(get_settings)) -> HealthResponse:  # noqa: B008
    return HealthResponse(status="ok", version=settings.app_version)
