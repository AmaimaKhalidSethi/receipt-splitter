"""Shared API schema pieces. Request models forbid unknown fields (blocks mass assignment)."""

import uuid
from datetime import date, datetime
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

T = TypeVar("T")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Envelope(BaseModel, Generic[T]):  # noqa: UP046 - explicit Generic keeps FastAPI/OpenAPI happy
    data: T


# Money arrives as a decimal STRING and is parsed by the strict integer money parser.
AmountStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24)]
CurrencyCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
PolicyName = Annotated[str, StringConstraints(pattern=r"^(giveaway_box|round_robin)$")]
ParticipantName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Limit = Annotated[int, Field(ge=1, le=100)]

__all__ = [
    "AmountStr",
    "CurrencyCode",
    "Envelope",
    "Limit",
    "ParticipantName",
    "PolicyName",
    "Strict",
    "date",
    "datetime",
    "uuid",
]
