"""Time the OCR pipeline on synthetic receipts. Run it ON THE TARGET HOST (e.g. a Render shell)
to learn real latency on a fractional CPU before trusting the free tier:

    python scripts/benchmark_ocr.py            # from backend/
"""

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.ocr import TesseractEngine  # noqa: E402
from app.services.ocr.pipeline import run_pipeline  # noqa: E402
from tests.ocr.receipt_images import faded, render_receipt  # noqa: E402

CASES = {
    "clean": lambda: render_receipt(),
    "faded": lambda: faded(render_receipt()),
    "upside-down (worst case: 2 attempts)": lambda: render_receipt().rotate(180, expand=True),
    "sideways (worst case: 4 attempts)": lambda: render_receipt().rotate(90, expand=True),
}

if __name__ == "__main__":
    engine = TesseractEngine()
    for name, make in CASES.items():
        img = make()
        times = []
        for _ in range(3):
            start = time.monotonic()
            result = run_pipeline(img, engine, timeout_s=120)
            times.append(time.monotonic() - start)
        print(
            f"{name:40} median {statistics.median(times):6.2f}s  "
            f"conf {result.ocr_confidence:5.1f}  total={result.draft.total}"
        )
