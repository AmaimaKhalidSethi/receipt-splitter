"""Exceptions raised by the financial engine. All derive from FinancialError."""


class FinancialError(Exception):
    """Base class: callers can catch this to handle any money-calculation failure."""


class InvalidAmountError(FinancialError):
    """A monetary amount was malformed, negative, too precise, or out of range."""


class UnsupportedCurrencyError(FinancialError):
    """The currency code is unknown or not currently active."""


class InvalidParticipantCountError(FinancialError):
    """Participant count is not an integer in the allowed range."""


class ReceiptTotalError(FinancialError):
    """Receipt components (items, tax, discount, tip) do not form a valid total."""


class InvariantViolation(FinancialError):
    """The conservation-of-money invariant failed. This indicates a bug, never user error."""
