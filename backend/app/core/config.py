"""Application settings, loaded from environment variables (and a local .env in development).

Written for pydantic-settings 2.16 / Pydantic 2.14.
Nothing secret has a default value here: secrets only ever come from the environment.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MAX_UPLOAD_BYTES_DEFAULT = 5 * 1024 * 1024  # 5 MB application-level limit (see ADR 001)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    app_version: str = "0.1.0"
    # JSON list in the environment, e.g. CORS_ALLOW_ORIGINS=["https://my-app.vercel.app"]
    cors_allow_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    max_upload_bytes: int = Field(MAX_UPLOAD_BYTES_DEFAULT, gt=0)

    @field_validator("cors_allow_origins")
    @classmethod
    def _no_wildcard_origins(cls, origins: list[str]) -> list[str]:
        if "*" in origins:
            msg = "CORS wildcard '*' is not allowed; list explicit origins"
            raise ValueError(msg)
        return origins

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
