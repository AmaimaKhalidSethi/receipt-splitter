import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.core.auth import JwtVerifier
from app.core.config import Settings
from app.main import create_app
from app.services.ocr import OCREngine

from .helpers import AUDIENCE, ISSUER, FakeEngine, StubJwks, auth, make_token, new_ec_key


@pytest.fixture(scope="session")
def ec_key() -> Any:
    return new_ec_key()


@pytest.fixture
def make_client(ec_key: Any) -> Callable[..., Any]:
    """Factory: make_client(db_url=None, engine=None, **settings) -> context manager yielding a client."""

    @contextmanager
    def factory(
        db_url: str | None = None, engine: OCREngine | None = None, **overrides: Any
    ) -> Iterator[TestClient]:
        base: dict[str, Any] = {
            "environment": "test",
            "supabase_url": "https://test.supabase.co",
            "rate_limit_upload_per_min": 1000,
            "rate_limit_api_per_min": 10_000,
            "rate_limit_calc_per_min": 10_000,
        }
        if db_url:
            base["database_url"] = db_url
        settings = Settings(_env_file=None, **{**base, **overrides})
        verifier = JwtVerifier(issuer=ISSUER, audience=AUDIENCE, jwks_client=StubJwks(ec_key))
        app = create_app(settings, verifier=verifier, engine=engine or FakeEngine())
        with TestClient(app) as client:
            yield client

    return factory


@pytest.fixture
def client(make_client: Callable[..., Any], db_url: str) -> Iterator[TestClient]:
    with make_client(db_url) as c:
        yield c


class User:
    def __init__(self, id: uuid.UUID, headers: dict[str, str]) -> None:
        self.id, self.headers = id, headers


@pytest.fixture
def make_user(db_url: str, ec_key: Any) -> Callable[[], User]:
    def factory() -> User:
        uid = uuid.uuid4()
        with psycopg.connect(db_url, autocommit=True) as c:
            c.execute(
                "insert into auth.users (id, email) values (%s, %s)", (uid, f"{uid}@example.test")
            )
        return User(uid, auth(make_token(ec_key, uid)))

    return factory


@pytest.fixture
def alice(make_user: Callable[[], User]) -> User:
    return make_user()


@pytest.fixture
def mallory(make_user: Callable[[], User]) -> User:
    return make_user()
