"""Image -> OCR -> DraftReceipt, within a hard time budget.

Stages: preprocess (grayscale/contrast/resize + quality metrics) -> OCR -> if confidence is poor,
retry rotated 180/90/270 degrees (EXIF-less sideways or upside-down photos) and keep the best
-> parse into an untrusted draft -> attach quality warnings. Nothing here finalises money.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, replace

from PIL import Image

from app.services.ocr.base import OCREngine, OCRResult, OCRTimeoutError
from app.services.ocr.preprocess import ImageQuality, preprocess, to_png_bytes
from app.services.receipt_parser import DraftReceipt, ParseWarning, parse_receipt

GOOD_ENOUGH_CONFIDENCE = 60.0
ROTATION_ORDER = (0, 180, 90, 270)


@dataclass(frozen=True, slots=True)
class PipelineResult:
    draft: DraftReceipt
    ocr_confidence: float
    rotation_degrees: int
    quality: ImageQuality
    engine: str


def _score(result: OCRResult) -> float:
    # confidence alone favours tiny garbage outputs; weight by how much text was found
    return result.mean_confidence * min(1.0, result.char_count / 60)


def run_pipeline(
    image: Image.Image,
    engine: OCREngine,
    *,
    timeout_s: float = 45.0,
    clock: Callable[[], float] = time.monotonic,
) -> PipelineResult:
    deadline = clock() + timeout_s
    gray, quality = preprocess(image)

    best: OCRResult | None = None
    best_rotation = 0
    for rotation in ROTATION_ORDER:
        remaining = deadline - clock()
        if remaining <= 0:
            break
        candidate_img = gray if rotation == 0 else gray.rotate(rotation, expand=True)
        try:
            result = engine.recognize(to_png_bytes(candidate_img), timeout_s=remaining)
        except OCRTimeoutError:
            break
        if best is None or _score(result) > _score(best):
            best, best_rotation = result, rotation
        if best.mean_confidence >= GOOD_ENOUGH_CONFIDENCE and best.char_count >= 20:
            break
    if best is None:
        raise OCRTimeoutError(f"OCR did not finish within {timeout_s}s")

    draft = parse_receipt(best.lines)
    extra: list[ParseWarning] = []
    if best.mean_confidence < GOOD_ENOUGH_CONFIDENCE:
        extra.append(
            ParseWarning(
                "low_ocr_confidence",
                "The text was hard to read. Please verify every field or retake the photo.",
            )
        )
    if best.mean_confidence < GOOD_ENOUGH_CONFIDENCE and quality.possibly_blurry:
        extra.append(
            ParseWarning(
                "possibly_blurry",
                "The photo looks blurry; a sharper photo will read more accurately.",
            )
        )
    if quality.low_contrast:
        extra.append(
            ParseWarning(
                "low_contrast", "The print looks faded; try better lighting or a flatter receipt."
            )
        )
    if best_rotation:
        extra.append(
            ParseWarning("rotated", f"The image was rotated {best_rotation} degrees to read it.")
        )
    return PipelineResult(
        draft=replace(draft, warnings=draft.warnings + tuple(extra)),
        ocr_confidence=best.mean_confidence,
        rotation_degrees=best_rotation,
        quality=quality,
        engine=engine.name,
    )
