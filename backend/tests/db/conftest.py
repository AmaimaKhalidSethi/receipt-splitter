"""Fixtures: a throwaway database per test session with shim + migrations applied.

Set TEST_DATABASE_ADMIN_URL to a superuser URL, e.g.
    postgresql://postgres:postgres@127.0.0.1:5432/postgres
Without it these tests are skipped locally. CI sets REQUIRE_DB=1 so they can never be
skipped silently there.
"""

import os
import uuid
from collections.abc import Iterator

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from app.repositories.migrations import apply_dev_shim, apply_migrations

ADMIN_URL = os.environ.get("TEST_DATABASE_ADMIN_URL")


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


@pytest.fixture
def conn(db_url: str) -> Iterator[psycopg.Connection]:
    """Superuser connection (autocommit off). Tests commit explicitly where they need to."""
    with psycopg.connect(db_url) as c:
        yield c
        c.rollback()
