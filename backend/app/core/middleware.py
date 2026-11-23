"""Pure-ASGI middleware: bounded request bodies and security headers.

BodySizeLimitMiddleware runs BEFORE multipart parsing: it rejects on a too-large Content-Length
and also counts bytes as they stream in (chunked uploads have no Content-Length), aborting as soon
as the limit is crossed, so an attacker cannot make the server buffer or spool gigabytes.
"""

import json
from collections.abc import Callable, MutableMapping
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_body

Scopeish = MutableMapping[str, Any]


class _BodyTooLargeError(Exception):
    pass


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp, *, limit_for_path: Callable[[str], int]) -> None:
        self.app = app
        self.limit_for_path = limit_for_path

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] in {"GET", "HEAD", "OPTIONS"}:
            await self.app(scope, receive, send)
            return
        limit = self.limit_for_path(scope["path"])
        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None:
            if not declared.isdigit():
                await self._reject(send, 400, "bad_request", "Invalid Content-Length.")
                return
            if int(declared) > limit:
                await self._reject(send, 413, "payload_too_large", "Request body too large.")
                return
        received = 0
        tripped = False  # set once the limit is crossed
        started = False  # a response has begun

        async def limited_receive() -> Message:
            nonlocal received, tripped
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    tripped = True
                    raise _BodyTooLargeError
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if tripped:
                # FastAPI turns ANY body-parsing exception into a generic 400. The real cause was
                # the size limit, so replace whatever the app tried to say with the honest 413.
                if not started:
                    started = True
                    await self._reject(send, 413, "payload_too_large", "Request body too large.")
                return
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _BodyTooLargeError:
            if not started:
                await self._reject(send, 413, "payload_too_large", "Request body too large.")

    @staticmethod
    async def _reject(send: Send, status: int, code: str, message: str) -> None:
        body = json.dumps(error_body(code, message)).encode()
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                    (b"connection", b"close"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


class RequireBearerMiddleware:
    """Reject POSTs to the given paths that carry no Bearer token BEFORE the body is read.

    FastAPI resolves auth dependencies only after parsing the multipart body, so without this an
    anonymous client could make the server receive and spool up to 5 MB per request just to be told
    401. This is a presence check only; the token itself is verified by the auth dependency.
    """

    def __init__(self, app: ASGIApp, *, paths: frozenset[str]) -> None:
        self.app = app
        self.paths = paths

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] == "POST" and scope["path"] in self.paths:
            value = dict(scope["headers"]).get(b"authorization", b"")
            if not (value[:7].lower() == b"bearer " and len(value.strip()) > 7):
                body = json.dumps(error_body("unauthorized", "Authentication required.")).encode()
                await send(
                    {
                        "type": "http.response.start",
                        "status": 401,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode()),
                            (b"www-authenticate", b"Bearer"),
                            (b"connection", b"close"),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return  # `receive` is never called: the request body is not read
        await self.app(scope, receive, send)


SECURITY_HEADERS = (
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"cache-control", b"no-store"),  # API responses contain personal financial data
    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
    (b"strict-transport-security", b"max-age=63072000; includeSubDomains"),
)


class SecurityHeadersMiddleware:
    def __init__(
        self, app: ASGIApp, *, docs_paths: tuple[str, ...] = ("/docs", "/openapi.json")
    ) -> None:
        self.app = app
        self.docs_paths = docs_paths

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        skip_csp = scope["path"] in self.docs_paths  # Swagger UI needs scripts; dev only

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                present = {k.lower() for k, _ in message["headers"]}
                extra = [
                    (k, v)
                    for k, v in SECURITY_HEADERS
                    if k not in present and not (skip_csp and k == b"content-security-policy")
                ]
                message["headers"] = [*message["headers"], *extra]
            await send(message)

        await self.app(scope, receive, send_with_headers)
