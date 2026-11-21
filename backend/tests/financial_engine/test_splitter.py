import pytest

from app.services.financial_engine import (
    GIVEAWAY_BOX,
    MAX_MINOR_UNITS,
    MAX_PARTICIPANTS,
    ROUND_ROBIN,
    FinancialError,
    InvalidAmountError,
    InvalidParticipantCountError,
    InvariantViolation,
    ReceiptTotalError,
    RemainderAllocation,
    SplitResult,
    compute_total_minor,
    get_policy,
    split_equally,
)


def test_spec_example_pkr_1004_among_3() -> None:
    r = split_equally(100400, 3)
    assert r.base_share_minor == 33466 and r.remainder_minor == 2
    assert r.shares_minor == (33466, 33466, 33466)
    assert r.giveaway_minor == 2
    assert r.base_share_minor * 3 + r.remainder_minor == 100400


def test_exact_division_leaves_empty_giveaway_box() -> None:
    r = split_equally(900, 3)
    assert (r.base_share_minor, r.remainder_minor, r.giveaway_minor) == (300, 0, 0)


def test_single_participant_pays_everything() -> None:
    r = split_equally(12345, 1)
    assert r.shares_minor == (12345,) and r.giveaway_minor == 0


def test_total_smaller_than_participants_goes_entirely_to_box() -> None:
    r = split_equally(2, 5)
    assert r.base_share_minor == 0 and r.giveaway_minor == 2 and sum(r.shares_minor) == 0


def test_round_robin_spreads_remainder_over_first_participants() -> None:
    r = split_equally(100400, 3, ROUND_ROBIN)
    assert r.shares_minor == (33467, 33467, 33466)
    assert r.giveaway_minor == 0 and sum(r.shares_minor) == 100400


def test_max_values_do_not_overflow_or_lose_money() -> None:
    r = split_equally(MAX_MINOR_UNITS, MAX_PARTICIPANTS)
    assert sum(r.shares_minor) + r.giveaway_minor == MAX_MINOR_UNITS


@pytest.mark.parametrize("bad", [0, -1, -100400])
def test_invalid_totals(bad: int) -> None:
    with pytest.raises(InvalidAmountError):
        split_equally(bad, 3)


@pytest.mark.parametrize("bad", [1004.0, "100", None, True])
def test_total_must_be_a_true_int(bad: object) -> None:
    with pytest.raises(InvalidAmountError):
        split_equally(bad, 3)  # type: ignore[arg-type]


def test_total_above_max_rejected() -> None:
    with pytest.raises(InvalidAmountError):
        split_equally(MAX_MINOR_UNITS + 1, 3)


@pytest.mark.parametrize("bad", [0, -1, MAX_PARTICIPANTS + 1, 2.0, "3", None, True])
def test_invalid_participants(bad: object) -> None:
    with pytest.raises(InvalidParticipantCountError):
        split_equally(100, bad)  # type: ignore[arg-type]


def test_get_policy_unknown() -> None:
    assert get_policy("giveaway_box") is GIVEAWAY_BOX
    with pytest.raises(FinancialError):
        get_policy("nope")


class _LeakyPolicy:
    """A buggy custom policy that destroys one minor unit. The splitter must catch it."""

    name = "leaky"

    def allocate(self, remainder: int, participants: int) -> RemainderAllocation:
        return RemainderAllocation(extras=(0,) * participants, giveaway_minor=max(remainder - 1, 0))


class _WrongLengthPolicy:
    name = "wrong_length"

    def allocate(self, remainder: int, participants: int) -> RemainderAllocation:
        return RemainderAllocation(extras=(0,), giveaway_minor=remainder)


def test_buggy_policies_are_rejected() -> None:
    with pytest.raises(InvariantViolation):
        split_equally(100400, 3, _LeakyPolicy())
    with pytest.raises(InvariantViolation):
        split_equally(100400, 3, _WrongLengthPolicy())


class TestComputeTotal:
    def test_basic(self) -> None:
        assert (
            compute_total_minor([50000, 30000], tax_minor=8000, discount_minor=5000, tip_minor=2000)
            == 85000
        )

    def test_discount_cannot_exceed_gross(self) -> None:
        with pytest.raises(ReceiptTotalError):
            compute_total_minor([100], 0, 101, 0)

    def test_zero_total_rejected(self) -> None:
        with pytest.raises(ReceiptTotalError):
            compute_total_minor([100], 0, 100, 0)

    def test_negative_and_float_components_rejected(self) -> None:
        for items, tax in (([-1], 0), ([1.5], 0), ([100], -5)):
            with pytest.raises(InvalidAmountError):
                compute_total_minor(items, tax, 0, 0)  # type: ignore[arg-type]

    def test_duplicate_items_are_summed_not_deduplicated(self) -> None:
        assert compute_total_minor([500, 500, 500], 0, 0, 0) == 1500


class TestSplitResultSafetyNet:
    """SplitResult re-verifies its own arithmetic, so even a buggy caller cannot build a result that
    creates or destroys money. These branches are unreachable via split_equally; test them directly."""

    GOOD = {
        "total_minor": 100400,
        "participant_count": 3,
        "base_share_minor": 33466,
        "remainder_minor": 2,
        "shares_minor": (33466, 33466, 33466),
        "giveaway_minor": 2,
        "policy": "giveaway_box",
    }

    def test_a_consistent_result_is_accepted(self) -> None:
        assert SplitResult(**self.GOOD).giveaway_minor == 2  # type: ignore[arg-type]

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("total_minor", 100401),  # total != base*n + remainder
            ("remainder_minor", 3),  # remainder not < n (and breaks Euclid)
            ("shares_minor", (33466, 33466)),  # wrong number of shares
            ("shares_minor", (33465, 33466, 33467)),  # a share below the base share
            ("giveaway_minor", 3),  # shares + giveaway != total
        ],
    )
    def test_inconsistent_results_are_rejected(self, field: str, value: object) -> None:
        with pytest.raises(InvariantViolation):
            SplitResult(**{**self.GOOD, field: value})  # type: ignore[arg-type]

    def test_remainder_out_of_range_is_rejected_even_when_euclid_holds(self) -> None:
        with pytest.raises(InvariantViolation, match="remainder"):
            SplitResult(
                total_minor=11,
                participant_count=3,
                base_share_minor=2,
                remainder_minor=5,
                shares_minor=(2, 2, 2),
                giveaway_minor=5,
                policy="giveaway_box",
            )
