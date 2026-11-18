import re

from hypothesis import given
from hypothesis import strategies as st

from app.services.financial_engine import DEFAULT_REGISTRY, parse_amount
from app.services.ocr import OCRLine
from app.services.receipt_parser import parse_receipt, parse_text

PKR = DEFAULT_REGISTRY.get("PKR")
AMOUNT_RE = re.compile(r"\d+\.\d{2}")


@given(
    st.lists(
        st.tuples(st.text(max_size=60), st.floats(min_value=0, max_value=100, allow_nan=False)),
        max_size=40,
    )
)
def test_parser_never_crashes_and_only_emits_well_formed_amounts(
    rows: list[tuple[str, float]],
) -> None:
    draft = parse_receipt([OCRLine(t, c) for t, c in rows])
    amounts = [i.line_total for i in draft.items]
    amounts += [
        a
        for a in (
            draft.subtotal,
            draft.tax,
            draft.tax_included,
            draft.discount,
            draft.tip,
            draft.total,
            draft.suggested_total,
        )
        if a
    ]
    for a in amounts:
        assert AMOUNT_RE.fullmatch(a), a
        parse_amount(a, PKR)  # always acceptable to the strict money parser


NAMES = st.sampled_from(
    ["Alpha Burger", "Beta Fries", "Gamma Salad", "Delta Pizza", "Epsilon Wrap"]
)
CENTS = st.integers(min_value=1, max_value=9_999_999)


def fmt(minor: int) -> str:
    return f"{minor // 100}.{minor % 100:02d}"


@given(st.lists(st.tuples(NAMES, CENTS), min_size=1, max_size=15))
def test_generated_receipts_roundtrip_exactly(items: list[tuple[str, int]]) -> None:
    total = sum(c for _, c in items)
    text = (
        "MY SHOP\n" + "\n".join(f"{n}   {fmt(c)}" for n, c in items) + f"\nTotal   {fmt(total)}\n"
    )
    d = parse_text(text)
    assert [(i.name, i.line_total) for i in d.items] == [(n, fmt(c)) for n, c in items]
    assert d.total == fmt(total)
    assert not {w.code for w in d.warnings} - {
        "currency_unknown",
        "date_missing",
        "possible_duplicate_items",
    }
