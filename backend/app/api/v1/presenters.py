"""Database rows -> API schemas. Minor units become decimal strings via the financial engine."""

from typing import Any

from app.schemas.api import (
    ItemOut,
    ParticipantOut,
    ReceiptOut,
    ReceiptSummaryOut,
    SplitOut,
    TransactionOut,
)
from app.services.financial_engine import DEFAULT_REGISTRY, format_amount

Row = dict[str, Any]


def money(minor: int, currency: str) -> str:
    return format_amount(minor, DEFAULT_REGISTRY.get(currency, active_only=False))


def split_out(row: Row) -> SplitOut:
    cur = row["currency_code"]
    return SplitOut(
        id=row["id"],
        receipt_id=row["receipt_id"],
        currency=cur,
        total=money(row["total_minor"], cur),
        participant_count=row["participant_count"],
        base_share=money(row["base_share_minor"], cur),
        remainder=money(row["remainder_minor"], cur),
        giveaway=money(row["giveaway_minor"], cur),
        policy=row["remainder_policy"],
        participants=[
            ParticipantOut(
                position=p["position"], name=p["name"], amount=money(p["amount_minor"], cur)
            )
            for p in row["participants"]
        ],
        created_at=row["created_at"],
    )


def receipt_out(row: Row) -> ReceiptOut:
    cur = row["currency_code"]
    return ReceiptOut(
        id=row["id"],
        merchant=row["merchant"],
        receipt_date=row["receipt_date"],
        currency=cur,
        subtotal=money(row["subtotal_minor"], cur),
        tax=money(row["tax_minor"], cur),
        discount=money(row["discount_minor"], cur),
        tip=money(row["tip_minor"], cur),
        total=money(row["total_minor"], cur),
        items=[
            ItemOut(
                position=i["position"],
                name=i["name"],
                quantity=i["quantity"],
                line_total=money(i["line_total_minor"], cur),
            )
            for i in row["items"]
        ],
        split=split_out(row["split"]) if row["split"] else None,
        created_at=row["created_at"],
    )


def summary_out(row: Row) -> ReceiptSummaryOut:
    return ReceiptSummaryOut(
        id=row["id"],
        merchant=row["merchant"],
        receipt_date=row["receipt_date"],
        currency=row["currency_code"],
        total=money(row["total_minor"], row["currency_code"]),
        has_split=row["has_split"],
        created_at=row["created_at"],
    )


def transaction_out(row: Row) -> TransactionOut:
    cur = row["currency_code"]
    return TransactionOut(
        id=row["id"],
        split_id=row["split_id"],
        kind=row["kind"],
        amount=money(row["amount_minor"], cur),
        balance_after=money(row["balance_after_minor"], cur),
        created_at=row["created_at"],
    )
