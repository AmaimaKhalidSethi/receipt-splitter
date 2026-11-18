"""Turn untrusted OCR lines into a DraftReceipt.

Principles: never raise on garbage input, never invent a figure, flag anything uncertain with a
warning, and prefer returning None over guessing. Amounts are Decimal-normalised strings; the
user confirms them before anything becomes money.
"""

import re
from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from app.services.ocr.base import OCRLine
from app.services.receipt_parser.models import DraftItem, DraftReceipt, ParseWarning

MAX_AMOUNT = Decimal(10**10)
LOW_CONFIDENCE = 70.0

# Characters OCR commonly confuses with digits, only repaired inside tokens that already look
# like prices (has a real digit and a decimal separator).
_DIGIT_FIX = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "|": "1", "S": "5", "B": "8"})
_DIGITISH = r"[0-9OoIl|SB]"
_AMOUNT_TAIL = re.compile(
    rf"(?P<neg>[-(]\s*)?(?:(?:rs\.?|pkr|usd|eur|[$€₨])\s*)?"
    rf"(?P<tok>{_DIGITISH}*[0-9]{_DIGITISH}*(?:,{_DIGITISH}{{3}})*(?:[.,]{_DIGITISH}{{1,2}})?)"
    rf"\)?\s*[A-Za-z]{{0,2}}\s*$",
    re.IGNORECASE,
)

_SUBTOTAL = re.compile(r"\bsub\s*-?\s*total\b", re.I)
_DISCOUNT = re.compile(r"\b(discount|promo(?:tion)?|coupon|savings?|rebate)\b", re.I)
_TIP = re.compile(r"\b(tip|gratuity|service\s*charge)\b", re.I)
_TAX = re.compile(r"\b(gst|vat|sales\s*tax|tax)\b", re.I)
_TAX_INCLUDED = re.compile(r"\b(incl(?:uded|usive|\.)?|included)\b", re.I)
_TOTAL = re.compile(
    r"\b(grand\s*total|total\s*(?:due|payable|amount)|amount\s*(?:due|payable)|"
    r"balance\s*due|net\s*(?:total|payable|amount)|total)\b",
    re.I,
)
_STRONG_TOTAL = re.compile(r"grand|due|payable|net", re.I)
_NOT_A_TOTAL = re.compile(r"\b(items?|qty|quantity|points?|savings?|discount|tax|gst|vat)\b", re.I)
_PAYMENT = re.compile(
    r"\b(cash|change|tendered|card|visa|master\s*card|credit|debit|paid|payment|received)\b", re.I
)
_HEADERISH = re.compile(
    r"\b(table|order|invoice|inv|receipt|bill|tel|phone|ntn|strn|token|cashier|date|time|no|id|"
    r"thank|welcome|www|http)\b|#|@",
    re.I,
)
_QTY_PREFIX = re.compile(r"^(\d{1,3})\s*[xX@*]?\s+(?=\D)")

_CURRENCY_WORDS = {"PKR": "PKR", "USD": "USD", "EUR": "EUR", "JPY": "JPY", "KWD": "KWD"}
_CURRENCY_PATTERNS = (
    (re.compile(r"\b(PKR|USD|EUR|JPY|KWD)\b"), None),
    (re.compile(r"(?<![A-Za-z])Rs\.?(?![A-Za-z])|₨"), "PKR"),
    (re.compile(r"€"), "EUR"),
    (re.compile(r"¥"), "JPY"),
    (re.compile(r"\$"), "USD"),
)

_MONTHS = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1
    )
}
_DATE_ISO = re.compile(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b")
_DATE_NUM = re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b")
_DATE_DMY_TEXT = re.compile(r"\b(\d{1,2})[\s-]+([A-Za-z]{3})[a-z]*\.?,?[\s-]+(\d{4})\b")
_DATE_MDY_TEXT = re.compile(r"\b([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})\b")


def _norm_amount(raw: str, *, allow_integer: bool) -> tuple[Decimal, bool] | None:
    """Return (value, digits_were_corrected) or None if the token is not a sane amount."""
    corrected = bool(re.search(r"[OoIl|SB]", raw))
    if corrected and not re.search(r"[.,]", raw):
        return None  # never "repair" letters inside a bare integer: too easy to invent a number
    tok = raw.translate(_DIGIT_FIX) if corrected else raw
    if not re.fullmatch(r"[0-9,.]+", tok):
        return None
    if "." in tok:
        whole, _, frac = tok.rpartition(".")
        whole = whole.replace(",", "")
    elif re.fullmatch(r"\d{1,3},\d{2}", tok):  # decimal comma: 12,50
        whole, frac = tok.split(",")
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+", tok) or tok.isdigit():
        whole, frac = tok.replace(",", ""), ""
    else:
        return None
    if not whole.isdigit() or (frac and not frac.isdigit()) or len(frac) > 2:
        return None
    if not frac and not allow_integer:
        return None
    value = Decimal(f"{whole}.{frac or '0'}")
    if value > MAX_AMOUNT:
        return None
    return value, corrected


def _fmt(value: Decimal) -> str:
    return f"{value:.2f}"


def _split_amount(line: str, *, allow_integer: bool) -> tuple[str, Decimal, bool, bool] | None:
    """Split 'Burger  450.00' into ('Burger', 450.00, negative, digits_corrected)."""
    m = _AMOUNT_TAIL.search(line)
    if not m:
        return None
    parsed = _norm_amount(m.group("tok"), allow_integer=allow_integer)
    if parsed is None:
        return None
    value, corrected = parsed
    head = line[: m.start()].rstrip(" .:-_")
    return head, value, bool(m.group("neg")), corrected


def _detect_currency(text: str) -> tuple[str | None, list[ParseWarning]]:
    found: set[str] = set()
    for pattern, fixed in _CURRENCY_PATTERNS:
        for m in pattern.finditer(text):
            found.add(fixed or _CURRENCY_WORDS[m.group(1)])
    if len(found) == 1:
        return next(iter(found)), []
    if not found:
        return None, [ParseWarning("currency_unknown", "No currency detected; please choose one.")]
    return None, [ParseWarning("currency_ambiguous", f"Several currencies seen: {sorted(found)}.")]


def _detect_date(text: str) -> tuple[date | None, list[ParseWarning]]:
    def build(y: int, m: int, d: int) -> date | None:
        try:
            parsed = date(y, m, d)
        except ValueError:
            return None
        return parsed if 2000 <= parsed.year <= 2100 else None

    if m := _DATE_ISO.search(text):
        d = build(int(m[1]), int(m[2]), int(m[3]))
        if d:
            return d, []
    if m := _DATE_NUM.search(text):
        a, b, y = int(m[1]), int(m[2]), int(m[3])
        if a > 12:
            d = build(y, b, a)
        elif b > 12:
            d = build(y, a, b)
        else:
            d = build(y, b, a)  # ambiguous: assume day-first (PK/UK), and say so
            if d and a != b:
                return d, [
                    ParseWarning(
                        "date_ambiguous", "Date could be day/month or month/day; assumed day first."
                    )
                ]
        if d:
            return d, []
    if m := _DATE_DMY_TEXT.search(text):
        mon = _MONTHS.get(m[2].lower())
        d = build(int(m[3]), mon, int(m[1])) if mon else None
        if d:
            return d, []
    if m := _DATE_MDY_TEXT.search(text):
        mon = _MONTHS.get(m[1].lower())
        d = build(int(m[3]), mon, int(m[2])) if mon else None
        if d:
            return d, []
    return None, [ParseWarning("date_missing", "No receipt date found.")]


def parse_receipt(lines: Sequence[OCRLine]) -> DraftReceipt:  # noqa: C901, PLR0912, PLR0915
    clean = [OCRLine(re.sub(r"\s+", " ", ln.text).strip(), ln.confidence) for ln in lines]
    clean = [ln for ln in clean if ln.text]
    full_text = "\n".join(ln.text for ln in clean)
    warnings: list[ParseWarning] = []
    conf: dict[str, float] = {}

    currency, w = _detect_currency(full_text)
    warnings += w
    receipt_date, w = _detect_date(full_text)
    warnings += w

    # Receipts that print prices without decimals (common for PKR) need integer matching.
    decimal_style = any(_split_amount(ln.text, allow_integer=False) is not None for ln in clean)

    subtotal: Decimal | None = None
    tax: Decimal | None = None
    tax_included: Decimal | None = None
    discount = Decimal(0)
    has_discount = False
    tip: Decimal | None = None
    total_candidates: list[tuple[int, int, Decimal, float]] = []  # (strength, index, value, conf)
    items: list[DraftItem] = []
    corrected_tokens = 0

    for idx, ln in enumerate(clean):
        text, lc = ln.text, ln.confidence
        low = text.lower()
        keyword_line = bool(
            _SUBTOTAL.search(low)
            or _DISCOUNT.search(low)
            or _TIP.search(low)
            or _TAX.search(low)
            or _TOTAL.search(low)
        )
        split = _split_amount(text, allow_integer=True)
        if split is None:
            continue
        head, value, negative, corrected = split
        has_decimals = _split_amount(text, allow_integer=False) is not None
        if corrected:
            corrected_tokens += 1
        if _PAYMENT.search(low):
            continue
        if _SUBTOTAL.search(low):
            subtotal, conf["subtotal"] = value, lc
        elif _DISCOUNT.search(low) and not _NOT_A_TOTAL.search(
            re.sub(r"discount|savings?", "", low)
        ):
            discount += value
            has_discount = True
            conf["discount"] = lc
        elif _TIP.search(low):
            tip, conf["tip"] = value, lc
        elif _TAX.search(low):
            if _TAX_INCLUDED.search(low):
                tax_included, conf["tax_included"] = value, lc
            else:
                tax, conf["tax"] = value, lc
        elif _TOTAL.search(low) and not _NOT_A_TOTAL.search(low):
            if has_decimals or not decimal_style:
                strength = 2 if _STRONG_TOTAL.search(low) else 1
                total_candidates.append((strength, idx, value, lc))
        elif (
            not keyword_line
            and head
            and (has_decimals or (not decimal_style and not _HEADERISH.search(low)))
        ):
            if negative:
                discount += value
                has_discount = True
                continue
            qty = 1
            if qm := _QTY_PREFIX.match(head):
                qty, head = int(qm[1]), head[qm.end() :]
            name = head.strip(" .:-_")
            if len(name) >= 2 and re.search(r"[A-Za-z]", name):
                items.append(
                    DraftItem(
                        name=name[:200], quantity=max(qty, 1), line_total=_fmt(value), confidence=lc
                    )
                )

    # --- choose the total -------------------------------------------------------------
    total: Decimal | None = None
    if total_candidates:
        best_strength = max(c[0] for c in total_candidates)
        pool = [c for c in total_candidates if c[0] == best_strength]
        chosen = pool[-1]  # the last strong "total" line is the final one on a receipt
        total, conf["total"] = chosen[2], chosen[3]
        if len({c[2] for c in total_candidates}) > 1:
            vals = ", ".join(sorted({_fmt(c[2]) for c in total_candidates}))
            warnings.append(
                ParseWarning(
                    "multiple_totals", f"Several different totals found ({vals}); please check."
                )
            )

    items_sum = sum((Decimal(i.line_total) for i in items), Decimal(0))
    base = subtotal if subtotal is not None else (items_sum if items else None)
    suggested: Decimal | None = None
    if base is not None:
        suggested = (
            base
            + (tax or Decimal(0))
            + (tip or Decimal(0))
            - (discount if has_discount else Decimal(0))
        )
    if total is None:
        warnings.append(
            ParseWarning("no_total", "No total found. The receipt may be cropped or unclear.")
        )
    elif suggested is not None and suggested != total:
        warnings.append(
            ParseWarning(
                "totals_mismatch",
                f"Items, tax, tip and discount add up to {_fmt(suggested)} "
                f"but the total reads {_fmt(total)}.",
            )
        )
        suggested = None if total is not None else suggested
    if not items:
        warnings.append(ParseWarning("no_items", "No line items recognised."))
    if subtotal is not None and items and subtotal != items_sum:
        warnings.append(
            ParseWarning(
                "subtotal_mismatch",
                f"Items add up to {_fmt(items_sum)} but subtotal reads {_fmt(subtotal)}.",
            )
        )
    if tax_included is not None:
        warnings.append(
            ParseWarning(
                "tax_inclusive", "Prices already include tax; it is shown for information only."
            )
        )
    if corrected_tokens:
        warnings.append(
            ParseWarning(
                "digit_corrected",
                f"{corrected_tokens} amount(s) had letters misread as digits and were "
                "corrected; please verify them.",
            )
        )
    seen: dict[tuple[str, str], int] = {}
    for it in items:
        seen[(it.name.lower(), it.line_total)] = seen.get((it.name.lower(), it.line_total), 0) + 1
    if any(c > 1 for c in seen.values()):
        warnings.append(
            ParseWarning(
                "possible_duplicate_items",
                "Some identical item lines appear more than once (kept as separate items).",
            )
        )

    # --- merchant -----------------------------------------------------------------------
    merchant: str | None = None
    for ln in clean[:5]:
        if (
            _split_amount(ln.text, allow_integer=True) is None
            and len(re.findall(r"[A-Za-z]", ln.text)) >= 3
            and not _HEADERISH.search(ln.text.lower())
        ):
            merchant, conf["merchant"] = ln.text[:200], ln.confidence
            break

    low_fields = sorted(k for k, v in conf.items() if v < LOW_CONFIDENCE)
    if low_fields:
        warnings.append(
            ParseWarning("low_confidence", f"Low OCR confidence for: {', '.join(low_fields)}.")
        )

    return DraftReceipt(
        merchant=merchant,
        receipt_date=receipt_date,
        currency=currency,
        items=tuple(items),
        subtotal=_fmt(subtotal) if subtotal is not None else None,
        tax=_fmt(tax) if tax is not None else None,
        tax_included=_fmt(tax_included) if tax_included is not None else None,
        discount=_fmt(discount) if has_discount else None,
        tip=_fmt(tip) if tip is not None else None,
        total=_fmt(total) if total is not None else None,
        suggested_total=_fmt(suggested) if suggested is not None and total is None else None,
        warnings=tuple(warnings),
        field_confidence=conf,
    )


def parse_text(text: str, confidence: float = 95.0) -> DraftReceipt:
    """Convenience for tests and tooling: parse plain text as if OCR'd at `confidence`."""
    return parse_receipt([OCRLine(t, confidence) for t in text.splitlines()])
