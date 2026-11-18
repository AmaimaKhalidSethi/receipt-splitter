"""Parsing and formatting of money as integer minor units. No floats anywhere.

Why integers: binary floats cannot represent 0.1 exactly, so sums drift and "lost change"
appears. Python ints are arbitrary precision (no overflow in Python); the *database* column
is BIGINT (max ~9.22e18), so we cap amounts far below that with MAX_MINOR_UNITS.
"""

import re

from app.services.financial_engine.currency import Currency
from app.services.financial_engine.errors import InvalidAmountError

# 10**12 minor units = 10 billion major units at 2 decimals; 1e7x below BIGINT's ceiling.
MAX_MINOR_UNITS = 10**12

# [0-9] (not \d) with re.ASCII: \d would also accept e.g. Arabic-Indic digits.
# Accepts "1004", "1004.50", "1,004.50". Rejects signs, exponents, spaces inside, "1.", ".5".
_AMOUNT_RE = re.compile(
    r"(?P<whole>(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+))(?:\.(?P<frac>[0-9]+))?", re.ASCII
)


def parse_amount(text: object, currency: Currency) -> int:
    """Parse a non-negative decimal string into integer minor units, strictly.

    Strict means: more fractional digits than the currency allows is an error, not a silent
    round. Rounding money is a business decision that must be explicit.
    """
    if not isinstance(text, str):
        raise InvalidAmountError(f"amount must be a string, got {type(text).__name__}")
    match = _AMOUNT_RE.fullmatch(text.strip())
    if match is None:
        raise InvalidAmountError(f"malformed amount: {text!r}")
    frac = match.group("frac") or ""
    if len(frac) > currency.exponent:
        raise InvalidAmountError(
            f"{currency.code} allows at most {currency.exponent} decimal places, got {len(frac)}"
        )
    whole = int(match.group("whole").replace(",", ""))
    minor = whole * currency.minor_per_major + (
        int(frac.ljust(currency.exponent, "0")) if frac else 0
    )
    if minor > MAX_MINOR_UNITS:
        raise InvalidAmountError("amount exceeds the supported maximum")
    return minor


def format_amount(minor: int, currency: Currency) -> str:
    """Format integer minor units as a plain decimal string (no grouping, no symbol)."""
    if isinstance(minor, bool) or not isinstance(minor, int) or minor < 0:
        raise InvalidAmountError(f"minor units must be a non-negative int, got {minor!r}")
    if currency.exponent == 0:
        return str(minor)
    whole, frac = divmod(minor, currency.minor_per_major)
    return f"{whole}.{frac:0{currency.exponent}d}"


def require_minor(value: object, name: str, *, allow_zero: bool = True) -> int:
    """Validate that `value` is a true int (not bool/float) in range."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidAmountError(
            f"{name} must be an int of minor units, got {type(value).__name__}"
        )
    if value < 0 or value > MAX_MINOR_UNITS or (value == 0 and not allow_zero):
        raise InvalidAmountError(f"{name} out of range: {value}")
    return value
