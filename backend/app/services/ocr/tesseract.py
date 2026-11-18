"""Tesseract adapter. Calls the `tesseract` CLI with the image on stdin and TSV on stdout.

Why the CLI and not pytesseract: no temp files (receipt images never touch disk), one fewer
dependency (pytesseract's last release was 2024), argument list with no shell, and a hard
subprocess timeout that actually kills runaway OCR.
Install: `apt-get install tesseract-ocr` (the Dockerfile does this).
"""

import os
import shutil
import subprocess  # noqa: S404 - fixed argv, no shell; see recognize()
from collections import defaultdict

from app.services.ocr.base import (
    OCRError,
    OCRLine,
    OCRResult,
    OCRTimeoutError,
    OCRUnavailableError,
)

_TSV_COLUMNS = 12  # level page block par line word left top width height conf text


def parse_tsv(tsv: str) -> OCRResult:
    """Group word rows (level 5) into lines; line confidence is the mean of its words."""
    words: dict[tuple[str, str, str, str], list[tuple[str, float]]] = defaultdict(list)
    order: list[tuple[str, str, str, str]] = []
    for row in tsv.splitlines()[1:]:
        cols = row.split("\t", _TSV_COLUMNS - 1)
        if len(cols) < _TSV_COLUMNS or cols[0] != "5":
            continue
        text = cols[11].strip()
        try:
            conf = float(cols[10])
        except ValueError:
            continue
        if not text or conf < 0:
            continue
        key = (cols[1], cols[2], cols[3], cols[4])
        if key not in words:
            order.append(key)
        words[key].append((text, conf))
    lines = tuple(
        OCRLine(
            text=" ".join(w for w, _ in words[k]),
            confidence=sum(c for _, c in words[k]) / len(words[k]),
        )
        for k in order
    )
    return OCRResult(lines=lines)


class TesseractEngine:
    name = "tesseract"

    def __init__(self, executable: str = "tesseract", lang: str = "eng", psm: int = 6) -> None:
        self._executable = executable
        self._lang = lang
        self._psm = psm  # 6 = assume a single uniform block of text (good for receipts)

    def recognize(self, image_png: bytes, *, timeout_s: float) -> OCRResult:
        path = shutil.which(self._executable)
        if path is None:
            raise OCRUnavailableError(f"tesseract executable not found: {self._executable!r}")
        cmd = [path, "stdin", "stdout", "--psm", str(self._psm), "-l", self._lang, "tsv"]
        # OMP_THREAD_LIMIT=1: on a fractional-CPU host, extra OpenMP threads only add contention.
        env = {**os.environ, "OMP_THREAD_LIMIT": "1"}
        try:
            proc = subprocess.run(  # noqa: S603 - argv list, no shell, path resolved via which()
                cmd, input=image_png, capture_output=True, timeout=timeout_s, env=env, check=False
            )
        except subprocess.TimeoutExpired as exc:  # run() kills the child before raising
            raise OCRTimeoutError(f"tesseract exceeded {timeout_s}s") from exc
        if proc.returncode != 0:
            raise OCRError(f"tesseract exited {proc.returncode}: {proc.stderr[:200]!r}")
        return parse_tsv(proc.stdout.decode("utf-8", errors="replace"))
