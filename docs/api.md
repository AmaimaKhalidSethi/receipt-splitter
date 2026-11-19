# API reference (v1)

Base path `/api/v1`. JSON in and out. Success: `{"data": ...}`. Error: `{"error": {"code", "message", "details?"}}`.
Money is always a **decimal string** (`"1004.00"`), never a float. Authenticated endpoints need
`Authorization: Bearer <Supabase access token>`. State-changing endpoints that create data need an
`Idempotency-Key: <uuid>` header (retries with the same key return the original result).

| Method & path | Auth | Purpose | Success | Main errors |
|---|---|---|---|---|
| GET `/health` | no | liveness (used for cold-start wake-up) | 200 `{status, version}` | |
| POST `/receipts/upload` | yes | multipart `file` (JPEG/PNG/WebP, max 5 MB); validates, queues OCR | 202 `{job_id}` + `Location` | 401, 413 `payload_too_large`/`image_too_large`, 415 `unsupported_type`/`type_mismatch`, 422 `invalid_image`/`animated_image`, 429/503 `ocr_busy`, 429 `rate_limited` |
| GET `/receipts/jobs/{job_id}` | yes | poll OCR job | 200 `{status: queued/processing/done/failed, draft?, error_code?}` | 404 `job_not_found` (also for other users' jobs) |
| POST `/receipts/confirm` | yes + key | persist what the user confirmed; server recomputes the total | 201 (200 on replay) receipt | 422 `invalid_amount`/`unsupported_currency`/`subtotal_mismatch`/`total_mismatch`/`invalid_receipt_total`/`validation_error` |
| GET `/receipts?limit&cursor` | yes | list own receipts (keyset pagination) | 200 `{items, next_cursor}` | 422 `invalid_cursor` |
| GET `/receipts/{id}` | yes | one receipt with items and split | 200 | 404 `receipt_not_found` |
| DELETE `/receipts/{id}` | yes | soft delete (ledger unaffected) | 204 | 404 |
| POST `/splits/calculate` | no (IP rate limited) | stateless preview | 200 shares, remainder, giveaway | 422 |
| POST `/splits/save` | yes + key | split a confirmed receipt; remainder to the Giveaway Box | 201 `{split, giveaway_balance, replayed}` | 404, 409 `already_split`, 422 |
| GET `/giveaway-box` | yes | balance per currency | 200 list | |
| GET `/giveaway-box/transactions?limit&cursor&currency` | yes | append-only ledger | 200 page | 422 |

Differences from the Phase 0 sketch: `POST /receipts/upload` returns a **job id** (poll-based OCR, ADR 001) and `confirm`
takes the full corrected receipt in the body, because the OCR draft is never stored server-side.
Global errors: 401 `unauthorized`, 413 `payload_too_large`, 429 `rate_limited` (+`Retry-After`), 500 `internal_error`, 503 `db_unavailable`/`auth_unavailable`.

## Examples
```http
POST /api/v1/splits/calculate
{"currency": "PKR", "total": "1004", "participants": 3}
-> 200 {"data": {"currency": "PKR", "total": "1004.00", "participant_count": 3, "base_share": "334.66",
        "remainder": "0.02", "shares": ["334.66", "334.66", "334.66"], "giveaway": "0.02", "policy": "giveaway_box"}}

POST /api/v1/receipts/confirm   (Idempotency-Key: 5f1c...)
{"currency": "PKR", "merchant": "Al-Barkat", "items": [{"name": "Karahi", "quantity": 2, "line_total": "1800.00"}], "tax": "288.00"}
-> 201 {"data": {"id": "...", "subtotal": "1800.00", "tax": "288.00", "total": "2088.00", "items": [...], "split": null}}

POST /api/v1/receipts/confirm
{"currency": "PKR", "items": [], "tax": "-5"}
-> 422 {"error": {"code": "invalid_amount", "message": "Amounts must be non-negative decimals within the currency's decimal places."}}
```

## How the frontend should handle failures
401 -> sign in again; 413/415/422 on upload -> show the specific message and let the user pick another image;
429/503 `ocr_busy` -> wait `Retry-After` seconds and retry; network error or very slow first call -> show the
"waking the server" state (Render cold start); 409 `already_split` -> open the existing split; 503 -> offer retry.
Never retry a non-idempotent POST without the same `Idempotency-Key`.
