# Security engineering

Security is part of the architecture, not a final checklist. This document maps each threat to the control
that stops it and the test that proves it. Test names refer to `backend/tests/`.

## Where each control lives

| Concern | Reverse proxy / platform | FastAPI middleware | Endpoint / service logic | Database |
|---|---|---|---|---|
| HTTPS, HSTS | Render + Vercel terminate TLS | `Strict-Transport-Security` header | | |
| Request body size | (platform limit, not relied on) | `BodySizeLimitMiddleware`: Content-Length check **and** streaming byte count, before multipart parsing | `read_bounded` re-checks the 5 MB file limit | |
| Upload content | | | `validate_image` (see below) | |
| Rate limiting | edge/CDN limiter if multi-instance | `RequireBearerMiddleware` (no body read for anonymous uploads) | `SlidingWindowLimiter` dependencies (per user / per IP) | |
| OCR concurrency, queue | | | `OcrJobService`: 1 worker, global + per-user pending caps, deadline | |
| Auth | | | `JwtVerifier` + `current_user_id` dependency | RLS (defence in depth) |
| Authorization (BOLA) | | | every query scoped by JWT `sub`; foreign ids look like missing ones | composite FKs, functions check ownership |
| Money integrity | | | server recomputes everything (`financial_engine`) | CHECKs, deferred triggers, append-only |
| Idempotency, races | | | `Idempotency-Key` required | advisory locks + row locks in SQL functions |

Slow requests (slowloris): uvicorn's keep-alive/timeouts and the platform's request timeouts apply; the app
also bounds work per request (one OCR worker, a hard OCR deadline, a 5 s DB pool timeout). Not load-tested.

## Upload pipeline (`services/upload_validation.py`)
1. bounded streaming read; 2. extension allow-list; 3. declared MIME allow-list; 4. magic-byte sniffing;
5. extension and MIME must agree with the real format; 6. header-only dimension and pixel check before decoding
(decompression bombs); 7. full decode with warnings promoted to errors (truncated/corrupt files);
8. single frame only; re-encode to a brand-new RGB image so EXIF/GPS/ICC cannot survive.
The client filename is never used for storage (images are not stored); UUID job ids are generated server-side.

**A bug this test suite caught:** `Image.convert("RGB")` returns a *copy that keeps EXIF/GPS* when the image is
already RGB. The first implementation relied on it, and `test_exif_and_gps_metadata_do_not_survive` failed. The fix
copies pixels into a new image. Similarly, FastAPI converts any body-parsing exception into a generic 400, so the
size middleware remembers that it tripped and rewrites the response to the correct 413.

## Threat table (OWASP API Security Top 10 lens)
| Threat | Control | Proof |
|---|---|---|
| Broken object-level authorization | owner-scoped queries, `user_id` from the verified token only, foreign ids indistinguishable from missing | `test_users_cannot_touch_each_others_receipts`, `test_ocr_jobs_are_private_to_their_owner`, DB RLS tests |
| Broken authentication | local JWT verification: algorithm allow-list, `exp/sub/aud/iss` required, no `alg=none`, no HS256 confusion | `tests/api/test_auth.py` |
| Mass assignment | every request model `extra="forbid"`; amounts never accepted from the client | `test_schema_violations_and_unknown_fields_are_422`, `test_client_cannot_dictate_split_amounts` |
| Unrestricted resource consumption | body limit, pixel limit, rate limits, queue caps, OCR deadline, pool timeout | `test_resource_controls.py`, `test_upload_security.py` |
| Injection (SQL) | parameterised queries only; SQL functions take typed parameters | `test_sql_injection_strings_are_stored_as_inert_text`, cursor/query-param tests |
| XSS | JSON-only API, `nosniff`, CSP `default-src 'none'`; React escapes output | `test_xss_payloads_are_returned_as_plain_json_never_html` |
| CSRF | Bearer tokens in the `Authorization` header, no cookies, `allow_credentials=False` | CORS tests |
| CORS misconfiguration | explicit origins, wildcard rejected at startup, https-only in production | `test_cors_*`, settings tests |
| Sensitive data exposure | generic errors, no echo of input, secrets are `SecretStr`, docs off in production | `test_error_envelope_is_consistent`, `test_unhandled_exceptions_return_a_generic_500`, `test_secrets_are_masked_in_repr` |
| Duplicate/replayed requests | required `Idempotency-Key`; DB replay + advisory lock | idempotency and concurrency tests |
| Lost updates on the Giveaway Box | `SELECT ... FOR UPDATE` + append-only ledger | `test_concurrent_deposits_never_lose_money` |
| Weak OCR output used as money | draft is advisory; confirm re-parses strictly and recomputes the total | `test_full_journey...`, parser tests |
| ReDoS via attacker-controlled OCR text | amount extraction is a linear backward scan; lines > 200 chars dropped; at most 400 lines parsed | `tests/ocr/test_parser_redos.py` (timing, linearity, 45k-example differential test) |
| Secrets in startup logs | `hide_input_in_errors=True`; JWT secret minimum length 32; messages never include values | `TestSecretsNeverLeakFromStartupErrors` |
| Anonymous clients forcing body parsing | `RequireBearerMiddleware` rejects uploads without a Bearer token before the body is read | `tests/test_early_auth.py`, `test_anonymous_chunked_upload_is_rejected_without_consuming_the_body` |
| Supply chain | exact pins >= 14 days old, `npm audit` in CI, SHA-pinned actions | CI |

## Insecure vs secure (from this codebase's design)

```python
# INSECURE: trusts the client for identity and for money; string-built SQL
@router.post("/splits/save")
def save(body: dict):
    cur.execute(f"insert into splits (user_id, amount) values ('{body['user_id']}', {body['amount']})")

# SECURE: identity from the verified token, amounts recomputed server-side, parameterised SQL function
@router.post("/splits/save")
def save_split(body: SaveSplitIn, key: IdempotencyKey, user: UserId, repo: RepoDep):
    receipt = repo.get_receipt(user, body.receipt_id)          # owner-scoped; foreign id -> 404
    result = split_equally(receipt["total_minor"], len(body.participant_names), get_policy(body.policy))
    repo.save_split(user, body.receipt_id, key, ...)           # one transaction, DB re-verifies
```

```python
# INSECURE: trusting the file extension / Content-Type; using the client's filename
open(f"/uploads/{file.filename}", "wb").write(await file.read())

# SECURE: magic bytes decide; extension and MIME must agree; header-only size check; re-encode; no storage
image = validate_image(read_bounded(file.file, 5 * 1024 * 1024), file.filename, file.content_type, ...)
```

## Checklist
- [x] No secrets in the frontend bundle; `VITE_*` values are public by design
- [x] Production refuses to start without DB/Supabase config or with non-https CORS origins
- [x] RLS enabled on every public table; browser roles have no write privileges
- [x] Service-role key and DB credentials only in backend environment variables
- [x] Rate limits per user/IP; honest about being per-process
- [x] Dependency CVE scanning in CI (`pip-audit`, `npm audit`)
- [ ] Not done / out of scope for the free tier: WAF, distributed rate limiting, audit-log shipping, virus scanning
      (images are decoded and re-encoded, never stored or executed), formal penetration test.


## Audit log
`docs/audit-2026-11-23.md` records the automated audit (findings, fixes, what was deliberately not fixed).
