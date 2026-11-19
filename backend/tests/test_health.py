from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def make_client(**overrides: object) -> TestClient:
    return TestClient(create_app(Settings(_env_file=None, **overrides)))  # type: ignore[arg-type]


def test_health_returns_ok_and_version_only() -> None:
    res = make_client().get("/api/v1/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "version": "0.1.0"}


def test_docs_available_in_development() -> None:
    assert make_client(environment="development").get("/docs").status_code == 200


def test_docs_and_openapi_disabled_in_production() -> None:
    client = make_client(
        environment="production",
        database_url="postgresql://u:p@localhost/db",
        supabase_url="https://x.supabase.co",
        cors_allow_origins=["https://app.example.com"],
    )
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_cors_allows_configured_origin() -> None:
    client = make_client(cors_allow_origins=["https://app.example.com"])
    res = client.options(
        "/api/v1/health",
        headers={"Origin": "https://app.example.com", "Access-Control-Request-Method": "GET"},
    )
    assert res.headers["access-control-allow-origin"] == "https://app.example.com"
    assert "access-control-allow-credentials" not in res.headers


def test_cors_rejects_unlisted_origin() -> None:
    client = make_client(cors_allow_origins=["https://app.example.com"])
    res = client.get("/api/v1/health", headers={"Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in res.headers
