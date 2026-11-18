"""OCR engine abstraction, Tesseract adapter, preprocessing and the receipt pipeline."""

from app.services.ocr.base import (
    OCREngine,
    OCRError,
    OCRLine,
    OCRResult,
    OCRTimeoutError,
    OCRUnavailableError,
)
from app.services.ocr.tesseract import TesseractEngine

__all__ = [
    "OCREngine",
    "OCRError",
    "OCRLine",
    "OCRResult",
    "OCRTimeoutError",
    "OCRUnavailableError",
    "TesseractEngine",
]
