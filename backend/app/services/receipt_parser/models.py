"""Draft receipt models. Amounts are plain decimal STRINGS ("1004.00"): this is untrusted,
advisory data shown to the user for review. Authoritative integer minor units are produced
only after the user confirms (see the confirm endpoint)."""

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True, slots=True)
class DraftItem:
    name: str
    quantity: int
    line_total: str
    confidence: float  # 0-100 from OCR


@dataclass(frozen=True, slots=True)
class ParseWarning:
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class DraftReceipt:
    merchant: str | None = None
    receipt_date: date | None = None
    currency: str | None = None
    items: tuple[DraftItem, ...] = ()
    subtotal: str | None = None
    tax: str | None = None
    tax_included: str | None = None  # informational: tax already inside the prices
    discount: str | None = None
    tip: str | None = None
    total: str | None = None
    suggested_total: str | None = None  # computed hint when no total was found
    warnings: tuple[ParseWarning, ...] = ()
    field_confidence: dict[str, float] = field(default_factory=dict)
