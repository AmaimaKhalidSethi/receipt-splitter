import pytest

from app.services.financial_engine import (
    DEFAULT_REGISTRY,
    MAX_MINOR_UNITS,
    Currency,
    CurrencyRegistry,
    InvalidAmountError,
    UnsupportedCurrencyError,
    format_amount,
    parse_amount,
)

PKR = DEFAULT_REGISTRY.get("PKR")
JPY = DEFAULT_REGISTRY.get("JPY", active_only=False)
KWD = DEFAULT_REGISTRY.get("KWD", active_only=False)


@pytest.mark.parametrize(
    ("text", "cur", "expected"),
    [
        ("1004", PKR, 100400),
        ("1004.00", PKR, 100400),
        ("1,004.5", PKR, 100450),
        ("0.01", PKR, 1),
        ("334.66", PKR, 33466),
        ("500", JPY, 500),  # 0-decimal currency
        ("1.234", KWD, 1234),  # 3-decimal currency
        ("  12.30 ", PKR, 1230),
    ],
)
def test_parse_valid(text: str, cur: Currency, expected: int) -> None:
    assert parse_amount(text, cur) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        "abc",
        "-5",
        "+5",
        "1e3",
        "1.",
        ".5",
        "1,00",
        "1,0000.00",
        "1 000",
        "NaN",
        "inf",
        "1.005",  # too many decimals for PKR: refuse, never silently round
        "٣٤٥",  # Arabic-Indic digits must not be accepted
        "１２３",  # full-width digits
        "10" + "0" * 20,
    ],
)
def test_parse_rejects_bad_input_for_pkr(text: str) -> None:
    with pytest.raises(InvalidAmountError):
        parse_amount(text, PKR)


def test_parse_rejects_non_strings_including_floats() -> None:
    for bad in (1004.0, 1004, None, True):
        with pytest.raises(InvalidAmountError):
            parse_amount(bad, PKR)


def test_zero_decimal_currency_rejects_fraction() -> None:
    with pytest.raises(InvalidAmountError):
        parse_amount("10.5", JPY)


def test_max_boundary() -> None:
    assert parse_amount("10000000000", PKR) == MAX_MINOR_UNITS
    with pytest.raises(InvalidAmountError):
        parse_amount("10000000000.01", PKR)


@pytest.mark.parametrize(
    ("minor", "cur", "text"),
    [
        (100400, PKR, "1004.00"),
        (1, PKR, "0.01"),
        (0, PKR, "0.00"),
        (500, JPY, "500"),
        (1234, KWD, "1.234"),
        (5, KWD, "0.005"),
    ],
)
def test_format(minor: int, cur: Currency, text: str) -> None:
    assert format_amount(minor, cur) == text


def test_format_rejects_negative_float_bool() -> None:
    for bad in (-1, 1.5, True):
        with pytest.raises(InvalidAmountError):
            format_amount(bad, PKR)  # type: ignore[arg-type]


def test_registry_active_vs_known() -> None:
    assert DEFAULT_REGISTRY.active_codes == {"PKR", "USD"}
    assert KWD.exponent == 3 and JPY.exponent == 0
    with pytest.raises(UnsupportedCurrencyError):
        DEFAULT_REGISTRY.get("KWD")  # known but not enabled
    with pytest.raises(UnsupportedCurrencyError):
        DEFAULT_REGISTRY.get("XXX", active_only=False)


def test_registry_can_activate_more_currencies_by_config() -> None:
    reg = CurrencyRegistry([Currency("JPY", 0), Currency("KWD", 3)], active=["JPY", "KWD"])
    assert reg.get("KWD").exponent == 3


def test_registry_rejects_active_code_not_known() -> None:
    with pytest.raises(ValueError, match="not in registry"):
        CurrencyRegistry([Currency("PKR", 2)], active=["USD"])


@pytest.mark.parametrize(
    ("code", "exp"), [("pkr", 2), ("PK", 2), ("PKR", -1), ("PKR", 9), ("PKR", True)]
)
def test_currency_validation(code: str, exp: int) -> None:
    with pytest.raises(ValueError):  # noqa: PT011
        Currency(code, exp)
