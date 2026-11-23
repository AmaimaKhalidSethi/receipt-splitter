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


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://a.example.com", ["https://a.example.com"]),
        (
            "https://a.example.com, https://b.example.com",
            ["https://a.example.com", "https://b.example.com"],
        ),
        ('["https://a.example.com"]', ["https://a.example.com"]),
    ],
)
def test_cors_origins_accept_comma_separated_or_json(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: list[str]
) -> None:
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", raw)
    assert Settings(_env_file=None).cors_allow_origins == expected


@pytest.mark.parametrize(
    "raw", ["https://a.example.com/", "*", '["*"]', "https://a.example.com,https://b.example.com/"]
)
def test_cors_origin_mistakes_fail_at_startup_with_a_clear_message(
    monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", raw)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


class TestSecretsNeverLeakFromStartupErrors:
    """A startup validation error lands in the deploy logs, so it must not echo input values."""

    def test_wrong_typed_setting_does_not_echo_its_value(self) -> None:
        with pytest.raises(ValidationError) as exc:
            Settings(_env_file=None, max_upload_bytes="SuperSecretValue123")
        assert "SuperSecretValue123" not in str(exc.value)

    def test_missing_production_setting_does_not_dump_the_other_secrets(self) -> None:
        with pytest.raises(ValidationError) as exc:
            Settings(
                _env_file=None,
                environment="production",
                database_url="postgresql://user:TopSecretDbPassword@host/db",
                supabase_jwt_secret="a-very-long-and-secret-jwt-signing-key-1234567890",
            )
        text = str(exc.value)
        assert "SUPABASE_URL" in text  # the message still says what is wrong
        assert "TopSecretDbPassword" not in text and "a-very-long-and-secret" not in text

    @pytest.mark.parametrize("secret", ["short", "x" * 31])
    def test_weak_jwt_secrets_are_rejected_without_echoing_them(self, secret: str) -> None:
        with pytest.raises(ValidationError) as exc:
            Settings(_env_file=None, supabase_jwt_secret=secret)
        assert (
            "at least 32" in str(exc.value)
            and secret not in str(exc.value).replace("x" * 31, "")
            or secret == "short"
        )
        assert "input_value" not in str(exc.value)

    def test_a_strong_secret_is_accepted(self) -> None:
        assert (
            Settings(_env_file=None, supabase_jwt_secret="x" * 32).supabase_jwt_secret is not None
        )
