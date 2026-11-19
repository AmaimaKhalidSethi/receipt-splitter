"""Giveaway Box: balances per currency and the append-only transaction history."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import ApiLimit, RepoDep
from app.api.v1.presenters import money, transaction_out
from app.core.auth import UserId
from app.repositories.postgres import decode_cursor
from app.schemas.api import BoxOut, Page, TransactionOut
from app.schemas.common import CurrencyCode, Envelope, Limit

router = APIRouter(prefix="/giveaway-box", tags=["giveaway-box"], dependencies=[ApiLimit])


@router.get("", response_model=Envelope[list[BoxOut]])
def get_boxes(user: UserId, repo: RepoDep) -> Envelope[list[BoxOut]]:
    return Envelope(
        data=[
            BoxOut(
                currency=r["currency_code"],
                balance=money(r["balance_minor"], r["currency_code"]),
                updated_at=r["updated_at"],
            )
            for r in repo.list_boxes(user)
        ]
    )


@router.get("/transactions", response_model=Envelope[Page[TransactionOut]])
def get_transactions(
    user: UserId,
    repo: RepoDep,
    limit: Annotated[Limit, Query()] = 20,
    cursor: str | None = None,
    currency: Annotated[CurrencyCode | None, Query()] = None,
) -> Envelope[Page[TransactionOut]]:
    rows, nxt = repo.list_transactions(user, limit, decode_cursor(cursor), currency)
    return Envelope(data=Page(items=[transaction_out(r) for r in rows], next_cursor=nxt))
