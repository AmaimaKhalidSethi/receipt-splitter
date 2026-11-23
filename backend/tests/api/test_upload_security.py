"""The upload endpoint is the primary attack surface: every control gets an attack test."""

import io
import os
import struct
import zlib
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.errors import AppError
from app.services.upload_validation import validate_image

from .helpers import EXT, MIME, auth, image_bytes, make_token, upload_files

URL = "/api/v1/receipts/upload"
LIMITS: dict[str, Any] = {"max_pixels": 12_000_000, "max_side": 6000}


def check(data: bytes, name: str | None, ctype: str | None) -> Image.Image:
    return validate_image(data, name, ctype, **LIMITS)


def code_of(data: bytes, name: str | None, ctype: str | None) -> str:
    with pytest.raises(AppError) as exc:
        check(data, name, ctype)
    return exc.value.code


def png_with_dimensions(w: int, h: int) -> bytes:
    """A tiny, structurally valid PNG whose header CLAIMS a huge size (a decompression bomb)."""

    def chunk(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(b"\x00"))
        + chunk(b"IEND", b"")
    )


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_valid_images_are_accepted_and_returned_as_fresh_rgb(fmt: str) -> None:
    img = check(image_bytes(fmt), "scan" + EXT[fmt], MIME[fmt])
    assert img.mode == "RGB" and img.size == (200, 120)


def test_extension_case_and_jpeg_alias_are_fine() -> None:
    check(image_bytes("PNG"), "SCAN.PNG", "image/png")
    check(image_bytes("JPEG"), "scan.jpeg", "image/jpeg")
    check(image_bytes("PNG"), "scan.png", "IMAGE/PNG; charset=binary")


@pytest.mark.parametrize(
    ("data", "name", "ctype", "expected"),
    [
        (b"", "a.png", "image/png", "empty_file"),
        (image_bytes("PNG"), None, "image/png", "unsupported_type"),  # no filename
        (image_bytes("PNG"), "noextension", "image/png", "unsupported_type"),
        (image_bytes("PNG"), "a.png.exe", "image/png", "unsupported_type"),  # double extension
        (image_bytes("PNG"), "a.png\x00.php", "image/png", "unsupported_type"),  # null-byte trick
        (image_bytes("PNG"), "a.png", None, "unsupported_type"),
        (image_bytes("PNG"), "a.png", "text/html", "unsupported_type"),
        (image_bytes("PNG"), "a.jpg", "image/png", "type_mismatch"),  # spoofed extension
        (image_bytes("PNG"), "a.png", "image/jpeg", "type_mismatch"),  # spoofed Content-Type
        (image_bytes("JPEG"), "a.png", "image/png", "type_mismatch"),
        (b"hello, I am not an image", "a.png", "image/png", "unsupported_type"),
        (
            b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
            "a.png",
            "image/png",
            "unsupported_type",
        ),
        (b"<?php system($_GET['c']); ?>", "shell.png", "image/png", "unsupported_type"),
        (b"GIF89a\x01\x00\x01\x00\x00\x00\x00;", "a.png", "image/png", "unsupported_type"),
        (b"%PDF-1.7 ...", "a.png", "image/png", "unsupported_type"),
        (b"BM" + b"\x00" * 60, "a.png", "image/png", "unsupported_type"),
        (
            b"\x89PNG\r\n\x1a\n" + b"garbage" * 20,
            "a.png",
            "image/png",
            "invalid_image",
        ),  # right magic, bad body
    ],
)
def test_spoofed_and_non_image_files_are_rejected(
    data: bytes, name: str | None, ctype: str | None, expected: str
) -> None:
    assert code_of(data, name, ctype) == expected


def test_decompression_bomb_is_rejected_from_the_header_before_decoding() -> None:
    bomb = png_with_dimensions(60_000, 60_000)  # claims 3.6 gigapixels in ~70 bytes
    assert len(bomb) < 200
    assert code_of(bomb, "a.png", "image/png") == "image_too_large"


@pytest.mark.parametrize("size", [(6001, 10), (10, 6001), (4000, 3001)])
def test_dimension_and_pixel_limits(size: tuple[int, int]) -> None:
    assert code_of(png_with_dimensions(*size), "a.png", "image/png") == "image_too_large"


def test_truncated_image_is_rejected() -> None:
    noisy = Image.frombytes("RGB", (300, 300), os.urandom(300 * 300 * 3))
    buf = io.BytesIO()
    noisy.save(buf, format="JPEG", quality=95)
    assert (
        code_of(buf.getvalue()[: len(buf.getvalue()) // 2], "a.jpg", "image/jpeg")
        == "invalid_image"
    )


def test_animated_images_are_rejected() -> None:
    buf = io.BytesIO()
    frames = [Image.new("RGB", (50, 50), c) for c in ("red", "blue")]
    frames[0].save(buf, format="WEBP", save_all=True, append_images=frames[1:], duration=100)
    assert code_of(buf.getvalue(), "a.webp", "image/webp") == "animated_image"


def test_exif_and_gps_metadata_do_not_survive() -> None:
    exif = Image.Exif()
    exif[0x010F] = "SecretPhoneMaker"
    exif[0x8825] = {1: "N", 2: (33.0, 43.0, 0.0)}  # GPS IFD
    buf = io.BytesIO()
    Image.new("RGB", (100, 80), "white").save(buf, format="JPEG", exif=exif)
    assert b"SecretPhoneMaker" in buf.getvalue()  # the input really carries metadata
    out = check(buf.getvalue(), "a.jpg", "image/jpeg")
    assert not out.getexif() and not out.info


def test_exif_orientation_is_applied_before_metadata_is_dropped() -> None:
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 CW when displayed
    buf = io.BytesIO()
    Image.new("RGB", (200, 100), "white").save(buf, format="JPEG", exif=exif)
    assert check(buf.getvalue(), "a.jpg", "image/jpeg").size == (100, 200)


def test_polyglot_trailing_data_is_discarded_by_reencoding() -> None:
    polyglot = image_bytes("PNG") + b"<html><script>alert(1)</script></html>"
    out = check(polyglot, "a.png", "image/png")
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    assert b"<script>" not in buf.getvalue()


# --------------------------------------------------------------------------- over HTTP


@pytest.fixture
def api(make_client: Callable[..., Any]) -> Iterator[TestClient]:
    with make_client() as c:
        yield c


@pytest.fixture
def headers(ec_key: Any) -> dict[str, str]:
    import uuid

    return auth(make_token(ec_key, uuid.uuid4()))


def test_upload_requires_authentication(api: TestClient) -> None:
    r = api.post(URL, files=upload_files(image_bytes()))
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"
    assert r.json()["error"]["code"] == "unauthorized"


def test_good_upload_returns_202_with_location(api: TestClient, headers: dict[str, str]) -> None:
    r = api.post(URL, files=upload_files(image_bytes()), headers=headers)
    assert r.status_code == 202
    job_id = r.json()["data"]["job_id"]
    assert r.headers["location"] == f"/api/v1/receipts/jobs/{job_id}"


def test_hostile_filenames_are_never_used(
    api: TestClient, headers: dict[str, str], tmp_path: Any
) -> None:
    before = set(os.listdir(os.getcwd()))
    r = api.post(
        URL, files=upload_files(image_bytes(), "../../../../etc/cron.d/evil.png"), headers=headers
    )
    assert r.status_code == 202  # the name is only inspected for its extension, then discarded
    assert set(os.listdir(os.getcwd())) == before and not (tmp_path / "evil.png").exists()


@pytest.mark.parametrize("name", ["a.png\x00.php", "a.php", "con.exe", "a.svg"])
def test_dangerous_filenames_are_rejected(
    api: TestClient, headers: dict[str, str], name: str
) -> None:
    r = api.post(URL, files=upload_files(image_bytes(), name), headers=headers)
    assert r.status_code == 415


def test_file_just_over_the_limit_is_rejected(api: TestClient, headers: dict[str, str]) -> None:
    body = b"\x89PNG\r\n\x1a\n" + b"\x00" * (5 * 1024 * 1024)  # 5 MB + 8 bytes
    r = api.post(URL, files=upload_files(body), headers=headers)
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"


def test_file_exactly_at_the_limit_is_not_rejected_for_size(
    api: TestClient, headers: dict[str, str]
) -> None:
    body = b"\x89PNG\r\n\x1a\n" + b"\x00" * (5 * 1024 * 1024 - 8)
    r = api.post(URL, files=upload_files(body), headers=headers)
    assert r.status_code == 422  # passes the size gate, then fails as a corrupt image


def test_huge_content_length_is_refused_before_the_body_is_read(
    api: TestClient, headers: dict[str, str]
) -> None:
    r = api.post(
        URL,
        content=b"x" * (6 * 1024 * 1024),
        headers={**headers, "content-type": "application/octet-stream"},
    )
    assert r.status_code == 413


def test_chunked_multipart_without_content_length_is_cut_off(
    api: TestClient, headers: dict[str, str]
) -> None:
    head = b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.png"\r\nContent-Type: image/png\r\n\r\n'

    def chunks() -> Iterator[bytes]:
        yield head
        for _ in range(200):  # would be 12.8 MB; the server must stop reading at the limit
            yield b"x" * 65_536

    r = api.post(
        URL,
        content=chunks(),
        headers={**headers, "content-type": "multipart/form-data; boundary=b"},
    )
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"


def test_oversize_is_rejected_even_without_credentials(api: TestClient) -> None:
    r = api.post(URL, content=b"x" * (6 * 1024 * 1024))
    assert r.status_code == 413  # cheap rejection happens before auth work


def test_oversized_json_bodies_are_rejected(api: TestClient, headers: dict[str, str]) -> None:
    r = api.post(
        "/api/v1/splits/calculate",
        content=b'{"x":"' + b"a" * 70_000 + b'"}',
        headers={**headers, "content-type": "application/json"},
    )
    assert r.status_code == 413


def test_bomb_over_http_is_a_clean_413(api: TestClient, headers: dict[str, str]) -> None:
    r = api.post(URL, files=upload_files(png_with_dimensions(60_000, 60_000)), headers=headers)
    assert r.status_code == 413 and r.json()["error"]["code"] == "image_too_large"


def test_error_responses_never_echo_internals(api: TestClient, headers: dict[str, str]) -> None:
    r = api.post(URL, files=upload_files(b"\x89PNG\r\n\x1a\nNOTREAL"), headers=headers)
    text = r.text
    assert "Traceback" not in text and "PIL" not in text and "NOTREAL" not in text


def test_anonymous_chunked_upload_is_rejected_without_consuming_the_body(api: TestClient) -> None:
    """Server must answer 401 right after the headers, not after receiving the whole upload."""
    consumed = 0
    head = b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.png"\r\nContent-Type: image/png\r\n\r\n'

    def chunks() -> Iterator[bytes]:
        nonlocal consumed
        yield head
        for _ in range(60):
            consumed += 1
            yield b"x" * 65_536

    r = api.post(URL, content=chunks(), headers={"content-type": "multipart/form-data; boundary=b"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"
    assert consumed < 60  # the client was not made to push the whole 3.9 MB first
