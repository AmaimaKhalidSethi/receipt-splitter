from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings

from .conftest import User
from .helpers import image_bytes, upload_files

API = "/api/v1"


@pytest.fixture
def plain(make_client: Callable[..., Any]) -> Iterator[TestClient]:
    with make_client() as c:
        yield c


def test_security_headers_on_every_response(plain: TestClient) -> None:
    for r in (
        plain.get(f"{API}/health"),
        plain.get(f"{API}/nope"),
        plain.post(f"{API}/splits/calculate", json={}),
    ):
        h = r.headers
        assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
        assert h["referrer-policy"] == "no-referrer" and h["cache-control"] == "no-store"
        assert (
            "default-src 'none'" in h["content-security-policy"]
            and "max-age" in h["strict-transport-security"]
        )


def test_error_envelope_is_consistent(plain: TestClient) -> None:
    assert plain.get(f"{API}/nope").json() == {
        "error": {"code": "not_found", "message": "Request could not be processed."}
    }
    assert plain.put(f"{API}/health").json()["error"]["code"] == "method_not_allowed"
    v = plain.post(
        f"{API}/splits/calculate",
        json={"currency": "pkr", "total": 5, "participants": "x", "secret": "TOPSECRET"},
    )
    body = v.json()["error"]
    assert v.status_code == 422 and body["code"] == "validation_error" and "TOPSECRET" not in v.text
    assert {"field", "issue"} <= set(body["details"][0])


def test_unhandled_exceptions_return_a_generic_500(
    make_client: Callable[..., Any], alice: User
) -> None:
    class Boom:
        def __getattr__(self, name: str) -> Any:
            raise RuntimeError("secret internal detail: /srv/app/db.py")

    with make_client() as c:
        c.app.state.repo = Boom()
        with TestClient(c.app, raise_server_exceptions=False) as safe:
            r = safe.get(f"{API}/receipts", headers=alice.headers)
    assert r.status_code == 500 and r.json()["error"]["code"] == "internal_error"
    assert "secret" not in r.text and "/srv" not in r.text and "Traceback" not in r.text


def test_cors_allows_only_configured_origins_and_never_credentials(
    make_client: Callable[..., Any],
) -> None:
    with make_client(cors_allow_origins=["https://app.example.com"]) as c:
        ok = c.options(
            f"{API}/receipts/confirm",
            headers={
                "Origin": "https://app.example.com",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,idempotency-key,content-type",
            },
        )
        assert ok.headers["access-control-allow-origin"] == "https://app.example.com"
        assert "access-control-allow-credentials" not in ok.headers
        bad = c.options(
            f"{API}/receipts/confirm",
            headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
        )
        assert "access-control-allow-origin" not in bad.headers
        put = c.options(
            f"{API}/receipts/confirm",
            headers={"Origin": "https://app.example.com", "Access-Control-Request-Method": "PUT"},
        )
        assert put.status_code == 400  # method not allowed cross-origin


def test_cors_headers_are_present_even_on_413_and_401(
    make_client: Callable[..., Any], ec_key: Any
) -> None:
    origin = {"Origin": "http://localhost:5173"}
    with make_client() as c:
        big = c.post(f"{API}/receipts/upload", content=b"x" * (6 * 1024 * 1024), headers=origin)
        unauth = c.post(f"{API}/receipts/upload", files=upload_files(image_bytes()), headers=origin)
    assert big.status_code == 413 and unauth.status_code == 401
    assert (
        unauth.headers["access-control-allow-origin"] == "http://localhost:5173"
    )  # the browser can read the error
    assert "access-control-allow-origin" in big.headers


def test_cors_exposes_retry_after_to_the_browser(make_client: Callable[..., Any]) -> None:
    with make_client(rate_limit_calc_per_min=1) as c:
        h = {"Origin": "http://localhost:5173"}
        body = {"currency": "PKR", "total": "100", "participants": 3}
        c.post(f"{API}/splits/calculate", json=body, headers=h)
        r = c.post(f"{API}/splits/calculate", json=body, headers=h)
    assert (
        r.status_code == 429
        and "retry-after" in r.headers.get("access-control-expose-headers", "").lower()
    )


def test_docs_are_disabled_in_production(make_client: Callable[..., Any]) -> None:
    with make_client(
        environment="production",
        database_url="postgresql://u:p@localhost/db",
        cors_allow_origins=["https://app.example.com"],
    ) as c:
        assert c.get("/docs").status_code == 404 and c.get("/openapi.json").status_code == 404


def test_docs_work_in_dev_and_still_get_other_headers(plain: TestClient) -> None:
    r = plain.get("/docs")
    assert r.status_code == 200 and r.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    "overrides",
    [
        {"environment": "production"},  # no DB / Supabase
        {"environment": "production", "database_url": "postgresql://u:p@h/d"},  # no Supabase URL
        {
            "environment": "production",
            "database_url": "postgresql://u:p@h/d",
            "supabase_url": "https://x.supabase.co",
            "cors_allow_origins": ["http://insecure.example"],
        },
        {"cors_allow_origins": ["*"]},
        {"max_upload_bytes": 0},
        {"db_pool_max": 0},
    ],
)
def test_unsafe_or_incomplete_settings_fail_at_startup(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **overrides)


def test_secrets_are_masked_in_repr() -> None:
    s = Settings(
        _env_file=None,
        database_url="postgresql://user:SuperSecret@h/d",
        supabase_jwt_secret="topsecret-" + "x" * 30,
    )
    assert (
        "SuperSecret" not in repr(s)
        and "topsecret-" not in repr(s)
        and "SuperSecret" not in str(s.model_dump())
    )


def test_readiness_checks_the_database(make_client: Callable[..., Any], db_url: str) -> None:
    with make_client(db_url) as c:
        r = c.get(f"{API}/health/ready")
    assert r.status_code == 200 and r.json() == {"status": "ok", "version": "0.1.0"}


def test_readiness_fails_with_503_when_the_database_is_unreachable(
    make_client: Callable[..., Any],
) -> None:
    with make_client("postgresql://nobody:x@127.0.0.1:1/none") as c:
        assert c.get(f"{API}/health").status_code == 200  # liveness unaffected
        r = c.get(f"{API}/health/ready")
    assert r.status_code == 503 and r.json()["error"]["code"] == "db_unavailable"


def test_readiness_without_a_configured_database_is_503(make_client: Callable[..., Any]) -> None:
    with make_client() as c:
        assert c.get(f"{API}/health/ready").status_code == 503


def test_readiness_is_rate_limited(make_client: Callable[..., Any], db_url: str) -> None:
    with make_client(db_url, rate_limit_calc_per_min=2) as c:
        assert [c.get(f"{API}/health/ready").status_code for _ in range(3)] == [200, 200, 429]
