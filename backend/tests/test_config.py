import pytest
from pydantic import ValidationError

from app.core.config import MAX_UPLOAD_BYTES_DEFAULT, Settings


def test_defaults_match_adr_001() -> None:
    s = Settings(_env_file=None)
    assert s.max_upload_bytes == MAX_UPLOAD_BYTES_DEFAULT == 5 * 1024 * 1024
    assert s.environment == "development"


def test_wildcard_cors_origin_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cors_allow_origins=["*"])


@pytest.mark.parametrize("bad", [0, -1])
def test_non_positive_upload_limit_is_rejected(bad: int) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, max_upload_bytes=bad)


def test_origins_parse_from_environment_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", '["https://a.example.com","https://b.example.com"]')
    assert Settings(_env_file=None).cors_allow_origins == [
        "https://a.example.com",
        "https://b.example.com",
    ]
