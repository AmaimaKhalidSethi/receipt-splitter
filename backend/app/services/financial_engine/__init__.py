"""Pure integer-minor-unit money maths. Imports nothing from FastAPI, OCR or the database."""

from app.services.financial_engine.currency import (
    DEFAULT_REGISTRY,
    Currency,
    CurrencyRegistry,
)
from app.services.financial_engine.errors import (
    FinancialError,
    InvalidAmountError,
    InvalidParticipantCountError,
    InvariantViolation,
    ReceiptTotalError,
    UnsupportedCurrencyError,
)
from app.services.financial_engine.money import MAX_MINOR_UNITS, format_amount, parse_amount
from app.services.financial_engine.policies import (
    GIVEAWAY_BOX,
    POLICY_NAMES,
    ROUND_ROBIN,
    RemainderAllocation,
    RemainderPolicy,
    get_policy,
)
from app.services.financial_engine.splitter import (
    MAX_PARTICIPANTS,
    SplitResult,
    compute_total_minor,
    split_equally,
)

__all__ = [
    "DEFAULT_REGISTRY",
    "GIVEAWAY_BOX",
    "MAX_MINOR_UNITS",
    "MAX_PARTICIPANTS",
    "POLICY_NAMES",
    "ROUND_ROBIN",
    "Currency",
    "CurrencyRegistry",
    "FinancialError",
    "InvalidAmountError",
    "InvalidParticipantCountError",
    "InvariantViolation",
    "ReceiptTotalError",
    "RemainderAllocation",
    "RemainderPolicy",
    "SplitResult",
    "UnsupportedCurrencyError",
    "compute_total_minor",
    "format_amount",
    "get_policy",
    "parse_amount",
    "split_equally",
]
