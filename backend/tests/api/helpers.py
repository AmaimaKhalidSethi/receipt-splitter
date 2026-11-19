"""Test helpers: tokens, images, a controllable fake OCR engine."""

import io
import threading
import time
import uuid
from types import SimpleNamespace
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from PIL import Image

from app.services.ocr import OCRLine, OCRResult

ISSUER = "https://test.supabase.co/auth/v1"
AUDIENCE = "authenticated"


def new_ec_key() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256R1())


class StubJwks:
    """Stands in for PyJWKClient: always returns the given public key."""

    def __init__(self, key: ec.EllipticCurvePrivateKey, error: Exception | None = None) -> None:
        self._pub, self._error = key.public_key(), error

    def get_signing_key_from_jwt(self, token: str) -> Any:
        if self._error:
            raise self._error
        return SimpleNamespace(key=self._pub)


def make_token(
    key: Any,
    sub: Any,
    *,
    alg: str = "ES256",
    aud: str | None = AUDIENCE,
    iss: str | None = ISSUER,
    exp_in: int = 3600,
    drop: tuple[str, ...] = (),
) -> str:
    payload: dict[str, Any] = {
        "sub": str(sub) if sub is not None else None,
        "aud": aud,
        "iss": iss,
        "exp": int(time.time()) + exp_in,
        "role": "authenticated",
    }
    for k in drop:
        payload.pop(k, None)
    payload = {k: v for k, v in payload.items() if v is not None}
    return jwt.encode(payload, key, algorithm=alg)


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def image_bytes(fmt: str = "PNG", size: tuple[int, int] = (200, 120), **save_kwargs: Any) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (250, 250, 250)).save(buf, format=fmt, **save_kwargs)
    return buf.getvalue()


MIME = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
EXT = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp"}


def upload_files(
    data: bytes, filename: str = "receipt.png", content_type: str = "image/png"
) -> dict[str, Any]:
    return {"file": (filename, data, content_type)}


RECEIPT_LINES = [
    "AL-BARKAT RESTAURANT",
    "Date: 14/11/2026",
    "2 x Chicken Karahi 1,800.00",
    "Naan 60.00",
    "Subtotal 1,860.00",
    "GST 16% 297.60",
    "Total Rs. 2,157.60",
]


class FakeEngine:
    """Deterministic OCR engine. Optionally blocks on `gate` and records peak concurrency."""

    name = "fake"

    def __init__(self, lines: list[str] | None = None, gate: threading.Event | None = None) -> None:
        self.lines = lines or RECEIPT_LINES
        self.gate, self.calls, self.running, self.peak = gate, 0, 0, 0
        self._lock = threading.Lock()

    def recognize(self, image_png: bytes, *, timeout_s: float) -> OCRResult:
        with self._lock:
            self.calls += 1
            self.running += 1
            self.peak = max(self.peak, self.running)
        try:
            if self.gate is not None:
                self.gate.wait(timeout=10)
            return OCRResult(tuple(OCRLine(t, 95.0) for t in self.lines))
        finally:
            with self._lock:
                self.running -= 1


def uid() -> uuid.UUID:
    return uuid.uuid4()
