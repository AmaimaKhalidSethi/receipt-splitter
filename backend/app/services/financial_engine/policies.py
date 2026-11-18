"""Remainder policies: what to do with the indivisible leftover of an equal split.

An equal split of `total` among `n` gives `share = total // n` and `remainder = total % n`
with 0 <= remainder < n. The policy decides who ends up holding the remainder. The default
(GiveawayBoxPolicy) sends all of it to the Giveaway Box; RoundRobinPolicy spreads it one minor
unit at a time over the first participants. New policies (e.g. "round to nearest 5 and
donate the difference") only need to implement `allocate`; the splitter re-verifies every
policy's output, so a buggy policy cannot create or destroy money.
"""

from dataclasses import dataclass
from typing import Protocol

from app.services.financial_engine.errors import FinancialError


@dataclass(frozen=True, slots=True)
class RemainderAllocation:
    extras: tuple[int, ...]  # extra minor units added to each participant's base share
    giveaway_minor: int  # minor units sent to the Giveaway Box


class RemainderPolicy(Protocol):
    name: str

    def allocate(self, remainder: int, participants: int) -> RemainderAllocation: ...


class GiveawayBoxPolicy:
    """Everyone pays the same base share; the whole remainder goes to the Giveaway Box."""

    name = "giveaway_box"

    def allocate(self, remainder: int, participants: int) -> RemainderAllocation:
        return RemainderAllocation(extras=(0,) * participants, giveaway_minor=remainder)


class RoundRobinPolicy:
    """The first `remainder` participants each pay one extra minor unit. Giveaway Box gets 0."""

    name = "round_robin"

    def allocate(self, remainder: int, participants: int) -> RemainderAllocation:
        extras = tuple(1 if i < remainder else 0 for i in range(participants))
        return RemainderAllocation(extras=extras, giveaway_minor=0)


GIVEAWAY_BOX = GiveawayBoxPolicy()
ROUND_ROBIN = RoundRobinPolicy()
_POLICIES: dict[str, RemainderPolicy] = {p.name: p for p in (GIVEAWAY_BOX, ROUND_ROBIN)}
POLICY_NAMES = tuple(_POLICIES)


def get_policy(name: str) -> RemainderPolicy:
    try:
        return _POLICIES[name]
    except KeyError:
        raise FinancialError(f"unknown remainder policy: {name!r}") from None
