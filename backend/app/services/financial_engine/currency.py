"""Currency configuration: each currency's minor-unit exponent.

PKR/USD have 2 decimals (1 unit = 100 minor), JPY has 0, KWD has 3. The exponent is data,
not code, so supporting a new currency means adding a row, not changing arithmetic.
`active` is a separate switch: a currency can be known (structurally supported and tested)
without being enabled for users.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass

from app.services.financial_engine.errors import UnsupportedCurrencyError

_CODE_RE = re.compile(r"[A-Z]{3}")
MAX_EXPONENT = 4


@dataclass(frozen=True, slots=True)
class Currency:
    code: str
    exponent: int

    def __post_init__(self) -> None:
        if not _CODE_RE.fullmatch(self.code):
            msg = f"currency code must be 3 uppercase ASCII letters, got {self.code!r}"
            raise ValueError(msg)
        if isinstance(self.exponent, bool) or not 0 <= self.exponent <= MAX_EXPONENT:
            msg = f"exponent must be an int in [0, {MAX_EXPONENT}], got {self.exponent!r}"
            raise ValueError(msg)

    @property
    def minor_per_major(self) -> int:
        return int(10**self.exponent)


class CurrencyRegistry:
    def __init__(self, currencies: Iterable[Currency], active: Iterable[str]) -> None:
        self._known = {c.code: c for c in currencies}
        self._active = frozenset(active)
        unknown = self._active - self._known.keys()
        if unknown:
            msg = f"active currencies not in registry: {sorted(unknown)}"
            raise ValueError(msg)

    @property
    def active_codes(self) -> frozenset[str]:
        return self._active

    @property
    def known(self) -> dict[str, Currency]:
        return dict(self._known)

    def get(self, code: str, *, active_only: bool = True) -> Currency:
        currency = self._known.get(code)
        if currency is None:
            raise UnsupportedCurrencyError(f"unknown currency: {code!r}")
        if active_only and code not in self._active:
            raise UnsupportedCurrencyError(f"currency not enabled: {code!r}")
        return currency


# Keep in sync with the `currencies` seed in migrations/0001_init.sql (checked by a DB test).
DEFAULT_CURRENCIES = (
    Currency("PKR", 2),
    Currency("USD", 2),
    Currency("EUR", 2),
    Currency("JPY", 0),
    Currency("KWD", 3),
)
DEFAULT_ACTIVE = ("PKR", "USD")
DEFAULT_REGISTRY = CurrencyRegistry(DEFAULT_CURRENCIES, DEFAULT_ACTIVE)
