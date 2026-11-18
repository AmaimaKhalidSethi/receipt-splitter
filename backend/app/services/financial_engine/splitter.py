"""Equal split with a pluggable remainder policy, plus receipt total computation.

Mathematics (Euclidean division): for total T >= 0 and participants n >= 1 there is exactly
one pair (q, r) with  T = q*n + r  and  0 <= r < n.  Python's // and % compute that pair for
non-negative ints (for negatives they floor, which is why negative totals are rejected up
front instead of being allowed to produce surprising results).

Conservation invariant, enforced on every result:  sum(shares) + giveaway == T.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.services.financial_engine.errors import (
    InvalidParticipantCountError,
    InvariantViolation,
    ReceiptTotalError,
)
from app.services.financial_engine.money import MAX_MINOR_UNITS, require_minor
from app.services.financial_engine.policies import GIVEAWAY_BOX, RemainderPolicy

MAX_PARTICIPANTS = 1000


@dataclass(frozen=True, slots=True)
class SplitResult:
    total_minor: int
    participant_count: int
    base_share_minor: int
    remainder_minor: int
    shares_minor: tuple[int, ...]  # what each participant pays, in input order
    giveaway_minor: int
    policy: str

    def __post_init__(self) -> None:
        n = self.participant_count
        if self.base_share_minor * n + self.remainder_minor != self.total_minor:
            raise InvariantViolation("total != base_share * participants + remainder")
        if not 0 <= self.remainder_minor < n:
            raise InvariantViolation("remainder out of range")
        if len(self.shares_minor) != n or any(s < self.base_share_minor for s in self.shares_minor):
            raise InvariantViolation("shares inconsistent with base share")
        if sum(self.shares_minor) + self.giveaway_minor != self.total_minor:
            raise InvariantViolation("money not conserved: shares + giveaway != total")
        if self.giveaway_minor < 0:
            raise InvariantViolation("negative giveaway amount")


def validate_participants(participants: object) -> int:
    if isinstance(participants, bool) or not isinstance(participants, int):
        raise InvalidParticipantCountError("participants must be an integer")
    if not 1 <= participants <= MAX_PARTICIPANTS:
        raise InvalidParticipantCountError(f"participants must be between 1 and {MAX_PARTICIPANTS}")
    return participants


def split_equally(
    total_minor: int, participants: int, policy: RemainderPolicy = GIVEAWAY_BOX
) -> SplitResult:
    total = require_minor(total_minor, "total", allow_zero=False)
    n = validate_participants(participants)
    base, remainder = divmod(total, n)
    allocation = policy.allocate(remainder, n)
    # Never trust a policy: re-verify that it neither creates nor destroys money.
    if (
        len(allocation.extras) != n
        or any(e < 0 for e in allocation.extras)
        or allocation.giveaway_minor < 0
        or sum(allocation.extras) + allocation.giveaway_minor != remainder
    ):
        raise InvariantViolation(f"policy {policy.name!r} did not allocate exactly the remainder")
    return SplitResult(
        total_minor=total,
        participant_count=n,
        base_share_minor=base,
        remainder_minor=remainder,
        shares_minor=tuple(base + e for e in allocation.extras),
        giveaway_minor=allocation.giveaway_minor,
        policy=policy.name,
    )


def compute_total_minor(
    item_totals_minor: Sequence[int], tax_minor: int, discount_minor: int, tip_minor: int
) -> int:
    """total = sum(items) + tax + tip - discount, all in integer minor units."""
    items = [require_minor(v, "item total") for v in item_totals_minor]
    tax = require_minor(tax_minor, "tax")
    tip = require_minor(tip_minor, "tip")
    discount = require_minor(discount_minor, "discount")
    gross = sum(items) + tax + tip
    if discount > gross:
        raise ReceiptTotalError("discount exceeds the sum of items, tax and tip")
    total = gross - discount
    if total == 0:
        raise ReceiptTotalError("receipt total must be greater than zero")
    if total > MAX_MINOR_UNITS:
        raise ReceiptTotalError("receipt total exceeds the supported maximum")
    return total
