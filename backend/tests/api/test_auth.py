import uuid
from typing import Any

import jwt
import pytest

from app.core.auth import AuthUnavailableError, InvalidTokenError, JwtVerifier

from .helpers import AUDIENCE, ISSUER, StubJwks, make_token, new_ec_key

SUB = uuid.uuid4()


@pytest.fixture
def verifier(ec_key: Any) -> JwtVerifier:
    return JwtVerifier(issuer=ISSUER, audience=AUDIENCE, jwks_client=StubJwks(ec_key))


def test_valid_token_returns_subject(verifier: JwtVerifier, ec_key: Any) -> None:
    assert verifier.verify(make_token(ec_key, SUB)) == SUB


@pytest.mark.parametrize(
    "kwargs",
    [
        {"exp_in": -60},  # expired
        {"aud": "anon"},  # wrong audience
        {"iss": "https://evil.example/auth/v1"},  # wrong issuer
        {"drop": ("sub",)},  # no subject
        {"drop": ("exp",)},  # no expiry: never-expiring tokens are refused
        {"drop": ("aud",)},
    ],
)
def test_bad_claims_are_rejected(
    verifier: JwtVerifier, ec_key: Any, kwargs: dict[str, Any]
) -> None:
    with pytest.raises(InvalidTokenError):
        verifier.verify(make_token(ec_key, SUB, **kwargs))


def test_non_uuid_subject_is_rejected(verifier: JwtVerifier, ec_key: Any) -> None:
    with pytest.raises(InvalidTokenError):
        verifier.verify(make_token(ec_key, "not-a-uuid"))


def test_token_signed_by_another_key_is_rejected(verifier: JwtVerifier) -> None:
    with pytest.raises(InvalidTokenError):
        verifier.verify(make_token(new_ec_key(), SUB))


def test_tampered_payload_is_rejected(verifier: JwtVerifier, ec_key: Any) -> None:
    head, _payload, sig = make_token(ec_key, SUB).split(".")
    forged = jwt.utils.base64url_encode(
        b'{"sub":"%s","aud":"authenticated","iss":"%s","exp":9999999999}'
        % (str(uuid.uuid4()).encode(), ISSUER.encode())
    ).decode()
    with pytest.raises(InvalidTokenError):
        verifier.verify(f"{head}.{forged}.{sig}")


def test_alg_none_is_rejected(verifier: JwtVerifier) -> None:
    token = jwt.encode(
        {"sub": str(SUB), "aud": AUDIENCE, "iss": ISSUER, "exp": 9999999999},
        key=None,  # type: ignore[arg-type]
        algorithm="none",
    )
    with pytest.raises(InvalidTokenError):
        verifier.verify(token)


def test_hs256_is_refused_when_only_jwks_is_configured(verifier: JwtVerifier) -> None:
    """Algorithm-confusion attack: attacker signs HS256 using public material as the secret."""
    token = jwt.encode(
        {"sub": str(SUB), "aud": AUDIENCE, "iss": ISSUER, "exp": 9999999999},
        "x" * 40,
        algorithm="HS256",
    )
    with pytest.raises(InvalidTokenError):
        verifier.verify(token)


def test_hs256_works_only_when_a_legacy_secret_is_configured(ec_key: Any) -> None:
    secret = "legacy-secret-" + "x" * 32
    v = JwtVerifier(issuer=ISSUER, audience=AUDIENCE, hs256_secret=secret)
    ok = jwt.encode(
        {"sub": str(SUB), "aud": AUDIENCE, "iss": ISSUER, "exp": 9999999999},
        secret,
        algorithm="HS256",
    )
    assert v.verify(ok) == SUB
    with pytest.raises(InvalidTokenError):
        v.verify(make_token(ec_key, SUB))  # ES256 token, no JWKS configured


def test_garbage_tokens_are_rejected(verifier: JwtVerifier) -> None:
    for t in ("", "abc", "a.b.c", "a" * 5000):
        with pytest.raises(InvalidTokenError):
            verifier.verify(t)


def test_jwks_outage_is_a_503_not_a_401(ec_key: Any) -> None:
    v = JwtVerifier(
        issuer=ISSUER,
        audience=AUDIENCE,
        jwks_client=StubJwks(ec_key, jwt.PyJWKClientConnectionError("down")),
    )
    with pytest.raises(AuthUnavailableError):
        v.verify(make_token(ec_key, SUB))
