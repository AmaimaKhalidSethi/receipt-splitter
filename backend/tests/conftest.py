"""Shared fixtures. `db_url`: a throwaway database (shim + migrations applied) per test session.

Set TEST_DATABASE_ADMIN_URL to a superuser URL, e.g.
    postgresql://postgres:postgres@127.0.0.1:5432/postgres
Without it DB-backed tests are skipped locally. CI sets REQUIRE_DB=1 so they can never be
skipped silently there.
"""

import os
import uuid
from collections.abc import Iterator

import psycopg
import pytest
from hypothesis import HealthCheck, settings
from psycopg.conninfo import make_conninfo

from app.repositories.migrations import apply_dev_shim, apply_migrations

# Many examples by default; failing examples are stored in .hypothesis/ and replayed.
settings.register_profile(
    "default", max_examples=500, deadline=None, suppress_health_check=[HealthCheck.too_slow]
)
settings.load_profile("default")

ADMIN_URL = os.environ.get("TEST_DATABASE_ADMIN_URL")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"  # the ASGI middleware tests run on asyncio only


@pytest.fixture(scope="session")
def db_url() -> Iterator[str]:
    if not ADMIN_URL:
        if os.environ.get("REQUIRE_DB"):
            pytest.fail("REQUIRE_DB is set but TEST_DATABASE_ADMIN_URL is missing")
        pytest.skip("TEST_DATABASE_ADMIN_URL not set")
    name = f"receipt_test_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
        admin.execute(f'create database "{name}"')
    url = make_conninfo(ADMIN_URL, dbname=name)
    try:
        with psycopg.connect(url, autocommit=True) as conn:
            apply_dev_shim(conn)
            apply_migrations(conn)
        yield url
    finally:
        with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
            admin.execute(f'drop database if exists "{name}" with (force)')
