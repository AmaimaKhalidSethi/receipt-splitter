"""Fixtures for DB tests (`db_url` itself lives in tests/conftest.py).

Set TEST_DATABASE_ADMIN_URL to a superuser URL, e.g.
    postgresql://postgres:postgres@127.0.0.1:5432/postgres
Without it these tests are skipped locally. CI sets REQUIRE_DB=1 so they can never be
skipped silently there.
"""

from collections.abc import Iterator

import psycopg
import pytest


@pytest.fixture
def conn(db_url: str) -> Iterator[psycopg.Connection]:
    """Superuser connection (autocommit off). Tests commit explicitly where they need to."""
    with psycopg.connect(db_url) as c:
        yield c
        c.rollback()
