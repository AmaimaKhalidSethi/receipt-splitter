import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import (
    AmountStr,
    CurrencyCode,
    ParticipantName,
    PolicyName,
    Strict,
)

# ----------------------------------------------------------------------------- OCR jobs


class UploadAccepted(BaseModel):
    job_id: uuid.UUID
    status: Literal["queued"] = "queued"


class DraftItemOut(BaseModel):
    name: str
    quantity: int
    line_total: str
    confidence: float


class WarningOut(BaseModel):
    code: str
    message: str


class DraftOut(BaseModel):
    """UNTRUSTED OCR suggestion. The user must review and confirm before anything is saved."""

    merchant: str | None
    receipt_date: date | None
    currency: str | None
    items: list[DraftItemOut]
    subtotal: str | None
    tax: str | None
    tax_included: str | None
    discount: str | None
    tip: str | None
    total: str | None
    suggested_total: str | None
    warnings: list[WarningOut]
    field_confidence: dict[str, float]


class JobOut(BaseModel):
    job_id: uuid.UUID
    status: Literal["queued", "processing", "done", "failed"]
    draft: DraftOut | None = None
    ocr_confidence: float | None = None
    rotation_degrees: int | None = None
    engine: str | None = None
    error_code: str | None = None


# ----------------------------------------------------------------------------- receipts


class ItemIn(Strict):
    name: str = Field(min_length=1, max_length=200)
    quantity: int = Field(1, ge=1, le=10_000, strict=True)
    line_total: AmountStr


class ConfirmReceiptIn(Strict):
    currency: CurrencyCode
    merchant: str | None = Field(None, min_length=1, max_length=200)
    receipt_date: date | None = None
    items: list[ItemIn] = Field(default_factory=list, max_length=200)
    subtotal: AmountStr | None = None  # required only when there are no items
    tax: AmountStr = "0"
    discount: AmountStr = "0"
    tip: AmountStr = "0"
    total: AmountStr | None = None  # optional typo guard: must equal the server's computation


class ItemOut(BaseModel):
    position: int
    name: str
    quantity: int
    line_total: str


class ParticipantOut(BaseModel):
    position: int
    name: str
    amount: str


class SplitOut(BaseModel):
    id: uuid.UUID
    receipt_id: uuid.UUID
    currency: str
    total: str
    participant_count: int
    base_share: str
    remainder: str
    giveaway: str
    policy: str
    participants: list[ParticipantOut]
    created_at: datetime


class ReceiptSummaryOut(BaseModel):
    id: uuid.UUID
    merchant: str | None
    receipt_date: date | None
    currency: str
    total: str
    has_split: bool
    created_at: datetime


class ReceiptOut(BaseModel):
    id: uuid.UUID
    merchant: str | None
    receipt_date: date | None
    currency: str
    subtotal: str
    tax: str
    discount: str
    tip: str
    total: str
    items: list[ItemOut]
    split: SplitOut | None
    created_at: datetime


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None


# ----------------------------------------------------------------------------- splits


class CalculateIn(Strict):
    currency: CurrencyCode
    total: AmountStr
    participants: int = Field(ge=1, le=1000, strict=True)
    policy: PolicyName = "giveaway_box"


class CalculationOut(BaseModel):
    currency: str
    total: str
    participant_count: int
    base_share: str
    remainder: str
    shares: list[str]
    giveaway: str
    policy: str


class SaveSplitIn(Strict):
    receipt_id: uuid.UUID
    participant_names: list[ParticipantName] = Field(min_length=1, max_length=1000)
    policy: PolicyName = "giveaway_box"


class SavedSplitOut(BaseModel):
    split: SplitOut
    giveaway_balance: str
    replayed: bool


# ----------------------------------------------------------------------------- giveaway box


class BoxOut(BaseModel):
    currency: str
    balance: str
    updated_at: datetime


class TransactionOut(BaseModel):
    id: uuid.UUID
    split_id: uuid.UUID
    kind: str
    amount: str
    balance_after: str
    created_at: datetime
