# Testing strategy

Everything below was executed in the build sandbox unless marked **needs deployment**. Counts are from the final run.

| Layer | What | Count | Needs |
|---|---|---|---|
| Financial engine | unit, boundary, Hypothesis properties (500 examples each, both policies), purity guard, defensive-invariant tests | 85 | nothing |
| OCR + parser | parser cases (tax-inclusive, multiple totals, digit errors, cropped...), fuzz and round-trip properties, ReDoS timing and differential tests, Tesseract adapter, end-to-end synthetic receipts (clean, faded, rotated, blurred, cropped) | 82 | Tesseract binary |
| Database | migrations (idempotent, checksummed, failure leaves no trace), CHECKs, deferred triggers, append-only, RLS, privileges, idempotency, 8-12 way concurrency, cascade delete | 39 | PostgreSQL 16 |
| API security | JWT attacks (alg none, HS256 confusion, tampering), upload attacks (spoofing, bombs, truncation, polyglot, EXIF, oversize, chunked), BOLA, mass assignment, SQL injection, XSS, CORS, headers, error envelope | ~120 | PostgreSQL for flows |
| Resource controls | rate limits (per user, per IP, spoofed XFF), OCR queue caps, one-at-a-time OCR, job expiry, DB outage -> 503, concurrent HTTP requests | 29 | PostgreSQL |
| Contract | frontend TypeScript types vs backend OpenAPI schemas; API-level Hypothesis conservation test | 18 | nothing |
| Frontend | money utils, CSV injection, API client, review form, full wizard journey, auth gating, dashboard states, a11y roles | 73 | nothing (jsdom) |
| Smoke (real stack) | `scripts/smoke_test.py`: real uvicorn + PostgreSQL + Tesseract + JWT | 1 run | all, or **a deployed URL** |

Backend: **413 tests, 96% line coverage** (CI floor 92%). Frontend: 73 tests.

## Running
```bash
# backend (from backend/, venv active)
export TEST_DATABASE_ADMIN_URL=postgresql://postgres:postgres@127.0.0.1:5432/postgres   # a superuser URL
ruff check . && ruff format --check . && mypy app tests && pytest -q -W error --cov=app --cov-fail-under=92
# frontend (from frontend/)
npm run typecheck && npm run lint && npm test && npm run build
```
Without `TEST_DATABASE_ADMIN_URL` the DB-backed tests are skipped locally; CI sets `REQUIRE_DB=1` and
`REQUIRE_TESSERACT=1` so they cannot be skipped silently.

## How the tests were validated
Passing tests can be vacuous, so critical rules were **mutation-checked** (break the code, expect red):
money leak in a policy, bare-integer digit repair, strongest-total selection, payment lines as items,
owner scoping in the repository (BOLA), extension/content agreement, and a renamed API field vs the contract.
Several mutations initially survived; the tests were strengthened until they were caught.

Real defects found by the tests during development (all fixed): EXIF/GPS surviving re-encode (`convert("RGB")`
keeps metadata for RGB images); FastAPI swallowing the body-limit abort as a generic 400; trigger field access in PL/pgSQL
`CASE`; a token-provider registration race; lax coercion of `"3"` to `3` for participant counts; decompression bombs
reported as a generic 422.

## Expected outcomes for the hostile cases
| Attack | Expected |
|---|---|
| `.png` extension on JPEG bytes, or wrong Content-Type | 415 `type_mismatch` |
| text/SVG/PHP/GIF/PDF named `.png` | 415 `unsupported_type` |
| 60,000 x 60,000 px header in 70 bytes | 413 `image_too_large` before any pixel decode |
| truncated JPEG / right magic, junk body | 422 `invalid_image` |
| > 5 MB (Content-Length or chunked) | 413 `payload_too_large`, body not buffered |
| another user's receipt/job/split id | 404, identical to a missing id |
| `user_id`, `amounts`, `balance` in a body | 422 `validation_error` |
| `'); DROP TABLE...` as merchant/name/cursor | stored as inert text / 422 `invalid_cursor` |
| 7th upload in a minute | 429 + `Retry-After` |
| same Idempotency-Key, 8 concurrent requests | exactly one split, one deposit |

## Not covered (be honest)
- **Real-browser E2E** (Playwright) and screenshots: browser binaries are unavailable in the sandbox. Flow tests use Testing
  Library with a faithful fake server. Run a manual pass in a real browser before release.
- **Deployed behaviour** (needs deployment): cold starts, Render's real OCR latency at 0.1 CPU, Supabase pausing, real JWKS fetch,
  real CORS between the Vercel and Render origins. Use `scripts/smoke_test.py` and `scripts/benchmark_ocr.py` after deploying.
- Real-world receipt photos (only synthetic receipts were used), load testing, slowloris, formal penetration testing.
