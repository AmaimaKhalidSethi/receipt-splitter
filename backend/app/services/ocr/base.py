"""OCR abstraction: the rest of the app depends on this interface, never on a specific engine.

Swapping Tesseract for EasyOCR or a vision API means writing one new adapter that returns an
`OCRResult`. Engines receive *encoded image bytes*, which is what network APIs need and keeps
decoding concerns out of the adapters.
"""

from dataclasses import dataclass
from typing import Protocol


class OCRError(Exception):
    """OCR failed (engine crashed, bad output). Message is safe to log, not to show users."""


class OCRUnavailableError(OCRError):
    """The engine binary/service is not installed or reachable."""


class OCRTimeoutError(OCRError):
    """OCR exceeded its time budget."""


@dataclass(frozen=True, slots=True)
class OCRLine:
    text: str
    confidence: float  # 0-100, mean word confidence reported by the engine


@dataclass(frozen=True, slots=True)
class OCRResult:
    lines: tuple[OCRLine, ...]

    @property
    def char_count(self) -> int:
        return sum(len(line.text) for line in self.lines)

    @property
    def mean_confidence(self) -> float:
        """Confidence averaged over lines, weighted by line length (long lines matter more)."""
        total = self.char_count
        if total == 0:
            return 0.0
        return sum(line.confidence * len(line.text) for line in self.lines) / total


class OCREngine(Protocol):
    name: str

    def recognize(self, image_png: bytes, *, timeout_s: float) -> OCRResult: ...
