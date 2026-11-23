"""Anonymous uploads must be rejected BEFORE the multipart body is read (no spooling, no parsing)."""

import json
from collections.abc import MutableMapping
from typing import Any

import pytest

from app.core.middleware import RequireBearerMiddleware

PATH = "/api/v1/receipts/upload"


class BodyMustNotBeRead(AssertionError):
    pass


async def run(
    headers: list[tuple[bytes, bytes]], *, method: str = "POST", path: str = PATH
) -> tuple[list[dict[str, Any]], bool]:
    sent: list[dict[str, Any]] = []
    reached_app = False

    async def app(scope: Any, receive: Any, send: Any) -> None:
        nonlocal reached_app
        reached_app = True
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def receive() -> MutableMapping[str, Any]:
        raise BodyMustNotBeRead  # the middleware must never ask for the request body

    async def send(message: MutableMapping[str, Any]) -> None:
        sent.append(dict(message))

    mw = RequireBearerMiddleware(app, paths=frozenset({PATH}))
    await mw({"type": "http", "method": method, "path": path, "headers": headers}, receive, send)
    return sent, reached_app


@pytest.mark.anyio
@pytest.mark.parametrize(
    "headers",
    [
        [],
        [(b"authorization", b"")],
        [(b"authorization", b"Bearer")],
        [(b"authorization", b"Bearer ")],
        [(b"authorization", b"Basic dXNlcjpwYXNz")],
        [(b"authorization", b"bearertoken")],
    ],
)
async def test_missing_or_malformed_credentials_get_401_without_reading_the_body(
    headers: list[tuple[bytes, bytes]],
) -> None:
    sent, reached = await run(headers)
    assert not reached and sent[0]["status"] == 401
    assert (b"www-authenticate", b"Bearer") in sent[0]["headers"]
    assert json.loads(sent[1]["body"])["error"]["code"] == "unauthorized"


@pytest.mark.anyio
async def test_a_bearer_header_passes_through_to_be_verified_by_the_auth_dependency() -> None:
    sent, reached = await run([(b"authorization", b"Bearer abc.def.ghi")])
    assert reached and sent[0]["status"] == 200


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("method", "path"), [("GET", PATH), ("OPTIONS", PATH), ("POST", "/api/v1/splits/calculate")]
)
async def test_other_methods_and_paths_are_untouched(method: str, path: str) -> None:
    sent, reached = await run([], method=method, path=path)
    assert reached and sent[0]["status"] == 200
