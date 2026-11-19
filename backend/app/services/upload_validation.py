"""Validate untrusted uploads. Defence in depth, in this order (cheapest checks first):

 1. bounded streaming read (never reads past the limit)        -> 413
 2. non-empty, filename extension allow-list                    -> 400/415
 3. declared Content-Type allow-list (advisory, never trusted)  -> 415
 4. magic-byte signature (the real format)                      -> 415
 5. extension and Content-Type must AGREE with the signature    -> 415 (spoofing)
 6. header-only dimension check BEFORE decoding pixels          -> 413 (decompression bombs)
 7. full decode with Pillow warnings promoted to errors         -> 422 (malformed/truncated)
 8. single frame only; re-encode to a fresh RGB image           -> metadata (EXIF/GPS) dropped
The client's filename is never used for storage: images are not stored at all.
"""

import io
import warnings
from typing import BinaryIO

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.errors import AppError

CHUNK = 64 * 1024
# kind -> (allowed extensions, allowed MIME types)
ALLOWED: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "jpeg": (frozenset({".jpg", ".jpeg"}), frozenset({"image/jpeg"})),
    "png": (frozenset({".png"}), frozenset({"image/png"})),
    "webp": (frozenset({".webp"}), frozenset({"image/webp"})),
}
ALL_EXTENSIONS = frozenset().union(*(e for e, _ in ALLOWED.values()))
ALL_MIME = frozenset().union(*(m for _, m in ALLOWED.values()))


def sniff_kind(head: bytes) -> str | None:
    """Identify the format from magic bytes only."""
    if head[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def read_bounded(stream: BinaryIO, max_bytes: int) -> bytes:
    """Read at most max_bytes; fail as soon as one byte more is seen (no unbounded buffering)."""
    buf = bytearray()
    while chunk := stream.read(CHUNK):
        buf += chunk
        if len(buf) > max_bytes:
            raise AppError(
                413, "payload_too_large", f"File exceeds the {max_bytes // (1024 * 1024)} MB limit."
            )
    return bytes(buf)


def _extension(filename: str | None) -> str:
    # Only the lower-cased suffix is inspected; the name itself is discarded.
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    return "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""


def validate_image(
    data: bytes,
    filename: str | None,
    content_type: str | None,
    *,
    max_pixels: int,
    max_side: int,
) -> Image.Image:
    if not data:
        raise AppError(400, "empty_file", "The uploaded file is empty.")
    ext = _extension(filename)
    if ext not in ALL_EXTENSIONS:
        raise AppError(415, "unsupported_type", "Only JPEG, PNG and WebP images are accepted.")
    declared = (content_type or "").split(";")[0].strip().lower()
    if declared not in ALL_MIME:
        raise AppError(415, "unsupported_type", "Only JPEG, PNG and WebP images are accepted.")
    kind = sniff_kind(data[:16])
    if kind is None:
        raise AppError(415, "unsupported_type", "The file is not a supported image.")
    exts, mimes = ALLOWED[kind]
    if ext not in exts or declared not in mimes:
        raise AppError(415, "type_mismatch", "File extension or type does not match its content.")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")  # DecompressionBombWarning/truncation -> exceptions
            probe = Image.open(io.BytesIO(data))  # reads the header only, no pixel decode yet
            width, height = probe.size
            if (
                width < 1
                or height < 1
                or width * height > max_pixels
                or max(width, height) > max_side
            ):
                raise AppError(413, "image_too_large", "Image dimensions are too large.")
            if (probe.format or "").lower() != kind:
                raise AppError(
                    415, "type_mismatch", "File extension or type does not match its content."
                )
            if getattr(probe, "n_frames", 1) > 1:
                raise AppError(422, "animated_image", "Animated images are not supported.")
            probe.verify()  # structural check (invalidates the object)
            opened = Image.open(io.BytesIO(data))
            opened.load()  # full decode: catches truncated/corrupt data
            upright = ImageOps.exif_transpose(opened) or opened  # apply orientation first
            # NOT convert("RGB"): for an RGB source Pillow returns a copy that KEEPS info/EXIF/GPS.
            # A brand-new image receiving only the pixels carries no metadata at all.
            clean = Image.new("RGB", upright.size)
            clean.paste(upright)
            return clean
    except AppError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise AppError(413, "image_too_large", "Image dimensions are too large.") from None
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
        Warning,
        MemoryError,
    ):
        raise AppError(
            422, "invalid_image", "The image could not be read; it may be corrupt."
        ) from None
