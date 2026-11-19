"""Split endpoints. The server computes every amount; the client only supplies WHO is splitting."""

from fastapi import APIRouter

from app.api.deps import ApiLimit, CalcLimit, IdempotencyKey, RepoDep
from app.api.v1.presenters import money, split_out
from app.core.auth import UserId
from app.core.errors import AppError
from app.schemas.api import CalculateIn, CalculationOut, SavedSplitOut, SaveSplitIn
from app.schemas.common import Envelope
from app.services.financial_engine import DEFAULT_REGISTRY, get_policy, parse_amount, split_equally

router = APIRouter(prefix="/splits", tags=["splits"])


@router.post("/calculate", response_model=Envelope[CalculationOut], dependencies=[CalcLimit])
def calculate(body: CalculateIn) -> Envelope[CalculationOut]:
    """Stateless preview. Public (no account needed) and rate limited per client IP."""
    currency = DEFAULT_REGISTRY.get(body.currency)
    result = split_equally(
        parse_amount(body.total, currency), body.participants, get_policy(body.policy)
    )
    return Envelope(
        data=CalculationOut(
            currency=body.currency,
            total=money(result.total_minor, body.currency),
            participant_count=result.participant_count,
            base_share=money(result.base_share_minor, body.currency),
            remainder=money(result.remainder_minor, body.currency),
            shares=[money(s, body.currency) for s in result.shares_minor],
            giveaway=money(result.giveaway_minor, body.currency),
            policy=result.policy,
        )
    )


@router.post(
    "/save", status_code=201, response_model=Envelope[SavedSplitOut], dependencies=[ApiLimit]
)
def save_split(
    body: SaveSplitIn, key: IdempotencyKey, user: UserId, repo: RepoDep
) -> Envelope[SavedSplitOut]:
    receipt = repo.get_receipt(
        user, body.receipt_id
    )  # owner-scoped: others' receipts are "not found"
    if receipt is None:
        raise AppError(404, "receipt_not_found", "Receipt not found.")
    result = split_equally(
        receipt["total_minor"], len(body.participant_names), get_policy(body.policy)
    )
    split_id, replayed = repo.save_split(
        user,
        body.receipt_id,
        key,
        policy=result.policy,
        base_share=result.base_share_minor,
        remainder=result.remainder_minor,
        giveaway=result.giveaway_minor,
        names=body.participant_names,
        amounts=result.shares_minor,
    )
    split = repo.get_split(user, split_id)
    if split is None:
        raise AppError(404, "receipt_not_found", "Receipt not found.")
    balance = repo.box_balance(user, receipt["currency_code"])
    return Envelope(
        data=SavedSplitOut(
            split=split_out(split),
            giveaway_balance=money(balance, receipt["currency_code"]),
            replayed=replayed,
        )
    )
