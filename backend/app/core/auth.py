"""Supabase JWT verification (local, no network call per request) and the auth dependency.

Rules: algorithm is chosen from an allow-list that depends on what we have keys for, never
trusted from the token ("alg": "none" and HS256-with-public-key confusion are rejected);
`exp`, `sub`, `aud` are required; issuer and audience are checked. The user id ALWAYS comes
from the verified token, never from the request body.
"""

import logging
import uuid
from typing import Annotated, Any, Protocol

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.errors import AppError

log = logging.getLogger("app.auth")
_bearer = HTTPBearer(auto_error=False)
UNAUTHORIZED = AppError(
    401, "unauthorized", "Authentication required.", headers={"WWW-Authenticate": "Bearer"}
)


class AuthUnavailableError(Exception):
    """Could not fetch signing keys (network). Fail closed with 503, not 401."""


class InvalidTokenError(Exception):
    pass


class TokenVerifier(Protocol):
    def verify(self, token: str) -> uuid.UUID: ...


class JwtVerifier:
    def __init__(
        self,
        *,
        issuer: str,
        audience: str = "authenticated",
        jwks_client: Any | None = None,
        hs256_secret: str | None = None,
        leeway_s: int = 10,
    ) -> None:
        self._issuer, self._audience, self._leeway = issuer, audience, leeway_s
        self._jwks, self._secret = jwks_client, hs256_secret

    @classmethod
    def for_supabase(
        cls, supabase_url: str, audience: str, hs256_secret: str | None
    ) -> "JwtVerifier":
        base = supabase_url.rstrip("/")
        client = jwt.PyJWKClient(
            f"{base}/auth/v1/.well-known/jwks.json", cache_keys=True, lifespan=600
        )
        return cls(
            issuer=f"{base}/auth/v1",
            audience=audience,
            jwks_client=client,
            hs256_secret=hs256_secret,
        )

    def verify(self, token: str) -> uuid.UUID:
        try:
            alg = jwt.get_unverified_header(token).get("alg")
            if alg in {"ES256", "RS256"} and self._jwks is not None:
                key: Any = self._jwks.get_signing_key_from_jwt(token).key
            elif alg == "HS256" and self._secret:
                key = self._secret
            else:
                raise InvalidTokenError("unsupported algorithm")
            claims = jwt.decode(
                token,
                key,
                algorithms=[alg],
                audience=self._audience,
                issuer=self._issuer,
                leeway=self._leeway,
                options={"require": ["exp", "sub", "aud", "iss"]},
            )
            return uuid.UUID(str(claims["sub"]))
        except jwt.PyJWKClientConnectionError as exc:
            raise AuthUnavailableError from exc
        except (jwt.PyJWTError, ValueError, KeyError, InvalidTokenError) as exc:
            raise InvalidTokenError from exc


def get_verifier(request: Request) -> TokenVerifier:
    verifier: TokenVerifier | None = request.app.state.verifier
    if verifier is None:
        raise AppError(503, "auth_unavailable", "Authentication is not configured.")
    return verifier


def current_user_id(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    verifier: Annotated[TokenVerifier, Depends(get_verifier)],
) -> uuid.UUID:
    if credentials is None:
        raise UNAUTHORIZED
    try:
        return verifier.verify(credentials.credentials)
    except InvalidTokenError:
        raise UNAUTHORIZED from None
    except AuthUnavailableError:
        log.warning("JWKS unavailable")
        raise AppError(
            503, "auth_unavailable", "Authentication is temporarily unavailable."
        ) from None


UserId = Annotated[uuid.UUID, Depends(current_user_id)]
