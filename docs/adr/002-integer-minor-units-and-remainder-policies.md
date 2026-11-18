# ADR 002: Integer minor units and pluggable remainder policies

- Status: Accepted
- Date: 2026-11-16

## Context

Splitting money must never create or destroy value. 1,004 PKR among 3 people is not divisible:
binary floats would drift, and naive rounding would lose or invent change.

## Decision

1. All authoritative amounts are **integers in minor units** (paisa, cents, yen, fils). Python `int`
   is arbitrary precision; the database uses `BIGINT`. Amounts are capped at 10^12 minor units
   (about seven orders of magnitude below BIGINT's ~9.22e18) so sums of many amounts cannot overflow.
2. **Currency exponent is data.** `Currency(code, exponent)` lives in a registry; PKR/USD are active,
   JPY (0 decimals) and KWD (3 decimals) are known and tested but inactive. Enabling a currency is a
   configuration change, not an arithmetic change.
3. Equal split uses Euclidean division: `T = q*n + r`, `0 <= r < n`. Inputs must be positive ints;
   negatives are rejected rather than relying on floor semantics.
4. **Remainder policy interface** (`RemainderPolicy.allocate`). Default `giveaway_box` sends the whole
   remainder to the Giveaway Box. `round_robin` gives the first `r` participants one extra minor unit.
   The splitter re-verifies every policy result, so a buggy policy cannot leak money.
5. Parsing is strict: no floats, no signs, no exponents, ASCII digits only, and *more decimals than
   the currency allows is an error* (rounding is a business decision, never implicit).
6. The engine imports nothing from FastAPI, OCR or the database (enforced by a test).

## Alternatives considered

- `decimal.Decimal` for storage: correct, but needs quantization rules everywhere; integers make
  the invariant `sum(shares) + giveaway == total` trivially checkable and map to BIGINT.
- Floats with rounding: rejected, cannot guarantee conservation.
- Unequal/weighted splits: designed for (policy interface + per-participant amounts persisted) but
  not implemented in the MVP.

## Consequences

- Every layer (parser, API, DB CHECK constraints) can re-verify the same invariant.
- Property tests (Hypothesis) cover 500 random cases per property for both policies.
