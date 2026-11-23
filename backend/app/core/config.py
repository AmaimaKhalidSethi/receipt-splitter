"""Application settings, loaded from environment variables (and a local .env in development).

Nothing secret has a default value: secrets only ever come from the environment, and production
refuses to start if required settings are missing (fail fast beats failing on the first request).
"""

import json
from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

MAX_UPLOAD_BYTES_DEFAULT = 5 * 1024 * 1024  # 5 MB application-level limit (see ADR 001)


class Settings(BaseSettings):
    # hide_input_in_errors: validation errors must NEVER echo input values. Otherwise a startup
    # error prints the whole input dict (DB password, JWT secret) to the logs.
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True
    )

    environment: Literal["development", "test", "production"] = "development"
    app_version: str = "0.1.0"
    # Either a JSON list or a comma-separated list, e.g.
    #   CORS_ALLOW_ORIGINS=["https://a.vercel.app","https://b.example.com"]
    #   CORS_ALLOW_ORIGINS=https://a.vercel.app,https://b.example.com
    # Origins are matched EXACTLY: no trailing slash, no wildcard.
    cors_allow_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )

    # --- uploads -------------------------------------------------------------------------
    max_upload_bytes: int = Field(MAX_UPLOAD_BYTES_DEFAULT, gt=0)
    # 12 MP covers phone photos (4000x3000); decoded RGB is ~36 MB, safe on a 512 MB host.
    upload_max_pixels: int = Field(12_000_000, gt=0)
    upload_max_side: int = Field(6_000, gt=0)

    # --- database & auth (Supabase) ------------------------------------------------------
    database_url: SecretStr | None = None
    db_pool_max: int = Field(4, ge=1, le=20)  # free-tier Postgres has few connections
    supabase_url: str | None = None  # https://<project-ref>.supabase.co
    supabase_jwt_audience: str = "authenticated"
    supabase_jwt_secret: SecretStr | None = None  # legacy HS256 projects only

    # --- resource controls ---------------------------------------------------------------
    ocr_timeout_s: float = Field(45.0, gt=0)
    ocr_max_pending_global: int = Field(4, ge=1)
    ocr_max_pending_per_user: int = Field(2, ge=1)
    ocr_job_ttl_s: int = Field(900, ge=60)
    rate_limit_upload_per_min: int = Field(6, ge=1)
    rate_limit_api_per_min: int = Field(120, ge=1)
    rate_limit_calc_per_min: int = Field(60, ge=1)
    # Number of trusted reverse-proxy hops (Render = 1) used to read the client IP from
    # X-Forwarded-For. 0 = ignore the header (it is spoofable when no proxy sets it).
    trusted_proxy_hops: int = Field(0, ge=0, le=3)

    @field_validator("supabase_jwt_secret")
    @classmethod
    def _strong_jwt_secret(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and len(value.get_secret_value()) < 32:
            msg = "SUPABASE_JWT_SECRET must be at least 32 characters"  # never include the value
            raise ValueError(msg)
        return value

    @field_validator("cors_allow_origins", mode="before")
    @classmethod
    def _parse_origins(cls, value: object) -> object:
        if isinstance(value, str):
            text = value.strip()
            return (
                json.loads(text)
                if text.startswith("[")
                else [o.strip() for o in text.split(",") if o.strip()]
            )
        return value

    @field_validator("cors_allow_origins")
    @classmethod
    def _clean_origins(cls, origins: list[str]) -> list[str]:
        if any(o.endswith("/") for o in origins):
            msg = "CORS origins must not end with '/' (browsers send no trailing slash)"
            raise ValueError(msg)
        return cls._no_wildcard_origins(origins)

    @classmethod
    def _no_wildcard_origins(cls, origins: list[str]) -> list[str]:
        if "*" in origins:
            msg = "CORS wildcard '*' is not allowed; list explicit origins"
            raise ValueError(msg)
        return origins

    @model_validator(mode="after")
    def _production_requirements(self) -> Self:
        if self.environment == "production":
            missing = [
                name
                for name, value in (
                    ("DATABASE_URL", self.database_url),
                    ("SUPABASE_URL", self.supabase_url),
                )
                if not value
            ]
            if missing:
                msg = f"missing required production settings: {', '.join(missing)}"
                raise ValueError(msg)
            if any(not o.startswith("https://") for o in self.cors_allow_origins):
                msg = "production CORS origins must use https://"
                raise ValueError(msg)
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def jwt_issuer(self) -> str | None:
        return f"{self.supabase_url.rstrip('/')}/auth/v1" if self.supabase_url else None


@lru_cache
def get_settings() -> Settings:
    return Settings()
