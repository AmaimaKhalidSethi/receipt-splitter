"""ReDoS regression tests. OCR text is attacker-controlled (they choose the image), so the parser
must stay fast on adversarial lines. History: the first amount regex backtracked cubically
(400 digits = 5 s, 800 digits > 15 s); a single-class regex was still quadratic. Now it is linear."""

import re
import time
from collections.abc import Callable
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.services.ocr import OCRLine
from app.services.receipt_parser import parse_receipt
from app.services.receipt_parser.parser import (
    MAX_LINE_CHARS,
    MAX_LINES,
    _norm_amount,
    _split_amount,
)

BUDGET_S = 0.5  # generous: real cost is milliseconds; the old code needed minutes

ADVERSARIAL = {
    "digits then junk": "1" * 4000 + "!",
    "digit-lookalikes then dot": "O1" * 2000 + ".",
    "comma groups": "1," * 3000 + "!",
    "spaces": "1 " * 5000,
    "keyword then digits": "Total " + "1" * 4000 + "x",
    "parens and minus": "-(" * 2000 + "1",
    "currency then digits": "Rs. " * 1500 + "9" * 1000 + "!",
    "mixed token chars": "1.O,S|B" * 800 + "?",
}


def timed(fn: Callable[[], object]) -> float:
    start = time.perf_counter()
    fn()
    return time.perf_counter() - start


@pytest.mark.parametrize("name", ADVERSARIAL)
def test_adversarial_lines_are_fast_through_the_public_parser(name: str) -> None:
    assert timed(lambda: parse_receipt([OCRLine(ADVERSARIAL[name], 90.0)])) < BUDGET_S


@pytest.mark.parametrize("name", ADVERSARIAL)
def test_the_amount_scanner_is_linear_even_without_the_input_caps(name: str) -> None:
    """Defence in depth: the caps are NOT what makes the scanner safe."""
    line = ADVERSARIAL[name] * 5  # tens of thousands of characters
    assert timed(lambda: _split_amount(line, allow_integer=True)) < BUDGET_S
    assert timed(lambda: _split_amount(line, allow_integer=False)) < BUDGET_S


def test_worst_case_under_the_caps_stays_small() -> None:
    lines = [OCRLine("1" * (MAX_LINE_CHARS - 1) + "!", 90.0)] * MAX_LINES  # used to cost 1.2 s
    assert timed(lambda: parse_receipt(lines)) < BUDGET_S


def test_overlong_lines_are_dropped_and_line_count_is_capped() -> None:
    d = parse_receipt(
        [
            OCRLine("Item 10.00", 90.0),
            OCRLine("x" * (MAX_LINE_CHARS + 1) + " 99.00", 90.0),
            OCRLine("Total 10.00", 90.0),
        ]
    )
    assert d.total == "10.00" and [i.name for i in d.items] == [
        "Item"
    ]  # the 99.00 junk line was ignored
    many = [OCRLine(f"Item{i} 1.00", 90.0) for i in range(MAX_LINES * 10)]
    assert len(parse_receipt(many).items) <= MAX_LINES
    assert (
        timed(lambda: parse_receipt([OCRLine("Item 1.00", 90.0)] * 1_000_000)) < 5
    )  # even a million lines


# ---- Differential test: new linear scanner == the intended regex semantics ---------------------

_REF = re.compile(
    r"(?P<neg>[-(]\s*)?(?:(?i:rs\.?|pkr|usd|eur)\s*|[$€₨]\s*)?"
    r"(?P<tok>[0-9OoIl|SB,.]+)\)?\s*[A-Za-z]{0,2}\s*$"
)


def reference(line: str, *, allow_integer: bool) -> tuple[str, Decimal, bool, bool] | None:
    m = _REF.search(line)
    if not m:
        return None
    parsed = _norm_amount(m.group("tok"), allow_integer=allow_integer)
    if parsed is None:
        return None
    value, corrected = parsed
    return line[: m.start()].rstrip(" .:-_"), value, bool(m.group("neg")), corrected


# receipt-like alphabet; only plain spaces (parse_receipt collapses all whitespace to one space first)
LINE = st.text(alphabet="0123456789OolIS B|,.-()$€₨ rsRSpkrPKRTAxeuUDEdg", max_size=26)


@given(LINE, st.booleans())
def test_linear_scanner_matches_the_reference_regex(line: str, allow_integer: bool) -> None:
    assert _split_amount(line, allow_integer=allow_integer) == reference(
        line, allow_integer=allow_integer
    )


@pytest.mark.parametrize(
    "line",
    [
        "Naan 60.00",
        "2 x Karahi 1,800.00",
        "Promo -100.00",
        "Discount (50.00)",
        "Total Rs. 2,157.60",
        "Item 12.50 T",
        "Tea $3.50",
        "Burger 45B",
        "Table 5B",
        "x",
        "",
        "   ",
        ".",
        ",,,",
        "(",
        "12.50)",
    ],
)
def test_scanner_matches_reference_on_known_shapes(line: str) -> None:
    for integer in (True, False):
        assert _split_amount(line, allow_integer=integer) == reference(line, allow_integer=integer)


@pytest.mark.parametrize(
    ("item", "line", "value"),
    [
        ("Item 1.00", "Total RS.1,200.00", "1200.00"),
        ("Item 1.00", "Total RS12.50", "12.50"),
        ("Item 1.00", "Total Rs.1,200.00", "1200.00"),
        ("Item 1.00", "Total rs 99.50", "99.50"),
        ("Item 1.00", "Total Rs 12.50", "12.50"),
        ("Item 7", "Total RS.500", "500.00"),  # integer-style receipt (no decimals anywhere)
        ("Item 7", "Total Rs.500", "500.00"),
    ],
)
def test_uppercase_rs_currency_prefix_is_never_misread_as_a_digit(
    item: str, line: str, value: str
) -> None:
    """Regression found by the differential test: S is an OCR lookalike for 5, but here it is a currency."""
    from app.services.receipt_parser import parse_text

    draft = parse_text(f"SHOP\n{item}\n{line}")
    assert draft.total == value and draft.currency == "PKR"
    assert "digit_corrected" not in {w.code for w in draft.warnings}
