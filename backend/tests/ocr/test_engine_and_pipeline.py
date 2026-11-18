import os
import shutil

import pytest
from PIL import Image

from app.services.ocr import (
    OCRError,
    OCRLine,
    OCRResult,
    OCRTimeoutError,
    OCRUnavailableError,
    TesseractEngine,
)
from app.services.ocr.pipeline import PipelineResult, run_pipeline
from app.services.ocr.preprocess import to_png_bytes
from app.services.ocr.tesseract import parse_tsv

from .receipt_images import RECEIPT_LINES, blurred, faded, render_receipt

needs_tesseract = pytest.mark.skipif(
    shutil.which("tesseract") is None, reason="tesseract not installed"
)

TSV = (
    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
    "4\t1\t1\t1\t1\t0\t0\t0\t9\t9\t-1\t\n"
    "5\t1\t1\t1\t1\t1\t0\t0\t9\t9\t96.5\tTotal\n"
    "5\t1\t1\t1\t1\t2\t0\t0\t9\t9\t90\t100.00\n"
    "5\t1\t1\t1\t2\t1\t0\t0\t9\t9\t-1\t \n"
    "5\t1\t1\t1\t2\t2\t0\t0\t9\t9\t50\tCash\n"
)


def test_parse_tsv_groups_words_into_lines_and_skips_junk() -> None:
    r = parse_tsv(TSV)
    assert [(ln.text, round(ln.confidence, 2)) for ln in r.lines] == [
        ("Total 100.00", 93.25),
        ("Cash", 50.0),
    ]


def test_parse_tsv_tolerates_malformed_rows() -> None:
    assert parse_tsv("header\nnot\ta\trow\n5\t1\t1\t1\t1\t1\t0\t0\t0\t0\tNaNx\tfoo\n").lines == ()


class FakeEngine:
    name = "fake"

    def __init__(self, results: list[OCRResult | Exception]) -> None:
        self.results, self.calls = results, 0

    def recognize(self, image_png: bytes, *, timeout_s: float) -> OCRResult:
        r = self.results[min(self.calls, len(self.results) - 1)]
        self.calls += 1
        if isinstance(r, Exception):
            raise r
        return r


GOOD = OCRResult(
    tuple(
        OCRLine(t, 95.0) for t in ["SHOP", "Item 10.00", "Total 10.00", "padding padding padding"]
    )
)
BAD = OCRResult((OCRLine("x y", 10.0),))


def test_pipeline_stops_after_first_good_result() -> None:
    eng = FakeEngine([GOOD])
    r = run_pipeline(render_receipt(), eng)
    assert eng.calls == 1 and r.draft.total == "10.00" and r.rotation_degrees == 0


def test_pipeline_retries_rotations_and_keeps_best() -> None:
    eng = FakeEngine([BAD, BAD, GOOD])  # 0 and 180 are bad, 90 is good
    r = run_pipeline(render_receipt(), eng)
    assert eng.calls == 3 and r.rotation_degrees == 90
    assert "rotated" in {w.code for w in r.draft.warnings}


def test_pipeline_warns_when_everything_is_unreadable() -> None:
    r = run_pipeline(render_receipt(), FakeEngine([BAD]))
    assert {"low_ocr_confidence", "no_total"} <= {w.code for w in r.draft.warnings}


def test_pipeline_raises_when_the_first_attempt_times_out() -> None:
    with pytest.raises(OCRTimeoutError):
        run_pipeline(render_receipt(), FakeEngine([OCRTimeoutError("slow")]))


def test_pipeline_respects_the_overall_deadline() -> None:
    ticks = iter([0.0, 0.0, 100.0, 100.0, 100.0])  # budget is gone after the first attempt
    eng = FakeEngine([BAD])
    r = run_pipeline(render_receipt(), eng, timeout_s=10, clock=lambda: next(ticks))
    assert eng.calls == 1 and r.ocr_confidence == 10.0


def test_missing_tesseract_binary_is_reported_clearly() -> None:
    with pytest.raises(OCRUnavailableError):
        TesseractEngine(executable="definitely-not-installed").recognize(b"x", timeout_s=1)


@needs_tesseract
def test_garbage_bytes_raise_ocr_error_not_a_crash() -> None:
    with pytest.raises(OCRError):
        TesseractEngine().recognize(b"this is not an image", timeout_s=10)


@needs_tesseract
def test_timeout_kills_tesseract_and_raises() -> None:
    with pytest.raises(OCRTimeoutError):
        TesseractEngine().recognize(to_png_bytes(render_receipt()), timeout_s=0.001)


# ---- end to end with the real engine on synthetic receipts --------------------------------


def _run(img: Image.Image) -> PipelineResult:
    return run_pipeline(img, TesseractEngine(), timeout_s=60)


def _codes(r: PipelineResult) -> set[str]:
    return {w.code for w in r.draft.warnings}


@needs_tesseract
def test_clean_receipt_end_to_end() -> None:
    d = _run(render_receipt()).draft
    assert d.merchant == "AL-BARKAT RESTAURANT"
    assert (d.subtotal, d.tax, d.total) == ("1980.00", "316.80", "2296.80")
    assert [i.line_total for i in d.items] == ["1800.00", "60.00", "120.00"]
    assert d.items[0].quantity == 2
    assert d.receipt_date is not None and d.receipt_date.isoformat() == "2026-11-14"
    assert not {w.code for w in d.warnings} - {"currency_unknown"}


@needs_tesseract
def test_faded_receipt_is_rescued_and_flagged() -> None:
    r = _run(faded(render_receipt()))
    assert r.draft.total == "2296.80" and "low_contrast" in _codes(r)


@needs_tesseract
@pytest.mark.parametrize("angle", [90, 180, 270])
def test_rotated_receipts_are_recovered(angle: int) -> None:
    r = _run(render_receipt().rotate(angle, expand=True))
    assert r.draft.total == "2296.80" and r.rotation_degrees != 0 and "rotated" in _codes(r)


@needs_tesseract
def test_small_phone_sized_text_is_upscaled() -> None:
    r = _run(render_receipt(size=16))
    assert r.draft.total == "2296.80"


@needs_tesseract
def test_cropped_receipt_without_total_is_flagged_not_guessed() -> None:
    r = _run(render_receipt(RECEIPT_LINES[:6]))
    assert r.draft.total is None and "no_total" in _codes(r)


@needs_tesseract
def test_heavy_blur_never_yields_a_silent_wrong_total() -> None:
    r = _run(blurred(render_receipt(), 5))
    assert "low_ocr_confidence" in _codes(r) and r.draft.total in (None, "2296.80")
    assert "possibly_blurry" in _codes(r)
