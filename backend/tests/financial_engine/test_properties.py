"""Property-based tests (Hypothesis): the invariants must hold for *any* valid input."""

from hypothesis import given
from hypothesis import strategies as st

from app.services.financial_engine import (
    DEFAULT_REGISTRY,
    GIVEAWAY_BOX,
    MAX_MINOR_UNITS,
    MAX_PARTICIPANTS,
    ROUND_ROBIN,
    Currency,
    RemainderPolicy,
    compute_total_minor,
    format_amount,
    parse_amount,
    split_equally,
)

totals = st.integers(min_value=1, max_value=MAX_MINOR_UNITS)
counts = st.integers(min_value=1, max_value=MAX_PARTICIPANTS)
policies = st.sampled_from([GIVEAWAY_BOX, ROUND_ROBIN])
currencies = st.sampled_from(list(DEFAULT_REGISTRY.known.values()))


@given(totals, counts, policies)
def test_conservation_of_money(total: int, n: int, policy: RemainderPolicy) -> None:
    r = split_equally(total, n, policy)
    assert sum(r.shares_minor) + r.giveaway_minor == total


@given(totals, counts, policies)
def test_euclidean_division_invariants(total: int, n: int, policy: RemainderPolicy) -> None:
    r = split_equally(total, n, policy)
    assert total == r.base_share_minor * n + r.remainder_minor
    assert 0 <= r.remainder_minor < n
    assert r.base_share_minor == total // n and r.remainder_minor == total % n


@given(totals, counts)
def test_default_policy_everyone_pays_the_same_and_box_gets_remainder(total: int, n: int) -> None:
    r = split_equally(total, n, GIVEAWAY_BOX)
    assert len(set(r.shares_minor)) == 1
    assert r.giveaway_minor == total % n


@given(totals, counts)
def test_round_robin_is_fair_to_within_one_minor_unit(total: int, n: int) -> None:
    r = split_equally(total, n, ROUND_ROBIN)
    assert r.giveaway_minor == 0
    assert max(r.shares_minor) - min(r.shares_minor) <= 1
    assert list(r.shares_minor) == sorted(r.shares_minor, reverse=True)  # extras go first


@given(totals, counts, policies)
def test_no_participant_pays_less_than_base_and_nothing_is_negative(
    total: int, n: int, policy: RemainderPolicy
) -> None:
    r = split_equally(total, n, policy)
    assert all(s >= r.base_share_minor >= 0 for s in r.shares_minor) and r.giveaway_minor >= 0


@given(currencies, st.integers(min_value=0, max_value=MAX_MINOR_UNITS))
def test_format_then_parse_roundtrips_for_every_exponent(currency: Currency, minor: int) -> None:
    assert parse_amount(format_amount(minor, currency), currency) == minor


@given(
    st.lists(st.integers(0, 10**9), max_size=50),
    st.integers(0, 10**9),
    st.integers(0, 10**9),
    st.integers(0, 10**9),
)
def test_receipt_total_formula(items: list[int], tax: int, discount: int, tip: int) -> None:
    gross = sum(items) + tax + tip
    if discount >= gross:
        return  # covered by example tests (error cases)
    assert compute_total_minor(items, tax, discount, tip) == gross - discount
