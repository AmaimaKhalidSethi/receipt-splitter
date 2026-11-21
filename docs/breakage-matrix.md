# Deployment breakage and troubleshooting matrix

How each item was established: **[repro]** reproduced in the build sandbox and covered by a test or command here;
**[design]** prevented by design and verified by tests; **[docs]** taken from platform documentation, *not* reproducible without a
real deployment (treat as a hypothesis to confirm on first deploy).

### 1. OCR system dependencies missing from the production image [repro]
- **Root cause:** Tesseract is an OS package, not a pip dependency; a Python-only image has none.
- **Symptoms:** uploads return 202, then the job ends `failed` with `error_code: ocr_unavailable`; log: `OCR engine unavailable`.
- **Reproduce:** `TesseractEngine(executable="not-installed").recognize(...)` raises `OCRUnavailableError` (`test_missing_tesseract_binary_is_reported_clearly`).
- **Diagnose:** Render logs; `which tesseract` inside a local `docker run`.
- **Fix:** install `tesseract-ocr tesseract-ocr-eng` in the Dockerfile (done).
- **Prevent:** the Dockerfile runs `tesseract --version` and checks `eng` at **build time**: a bad image fails the deploy, not a user.

### 2. Tesseract executable or language data not found [repro]
- **Root cause:** binary not on `PATH` for the runtime user, or `eng.traineddata` missing (`TESSDATA_PREFIX` wrong).
- **Symptoms:** job `failed`/`ocr_failed`; log: `tesseract exited 1: Error opening data file .../zzz.traineddata` (observed with a bogus language).
- **Reproduce:** `TesseractEngine(lang="zzz")`.
- **Diagnose:** `tesseract --list-langs` in the image as the app user (uid 10001).
- **Fix:** install the language pack package; do not rely on root-only paths.
- **Prevent:** build-time `tesseract --list-langs | grep -qx eng`.

### 3. EasyOCR model weights missing [design]
- **Root cause:** EasyOCR downloads about 94 MiB of weights on first use into a home directory; Render's disk is ephemeral, so every cold start downloads again.
- **Symptoms:** first OCR after each wake is very slow or times out; memory passes 512 MB (about 1 GB resident per a third-party CPU benchmark) and the instance is killed (OOM).
- **Reproduce:** not reproduced: EasyOCR is deliberately not installed (ADR 001/004).
- **Fix/Prevent:** stay on Tesseract for the free tier. If EasyOCR is ever added, bake the weights into the image and use a paid instance with 2 GB+ RAM.

### 4. Python dependency bundle too large [repro]
- **Root cause:** torch/opencv-style stacks balloon the image and RAM.
- **Symptoms:** slow builds, image-size or memory failures.
- **Measured:** runtime-only requirements install **26 packages, 95 MB** of site-packages, with zero dev packages (checked in a clean venv).
- **Prevent:** minimal pinned `requirements.txt`; dev tools in `requirements-dev.txt`; `.dockerignore` excludes tests and scripts.

### 5. Vercel request-body limits [docs]
- **Root cause:** Vercel Functions reject bodies over 4.5 MB (413 `FUNCTION_PAYLOAD_TOO_LARGE`); the app allows 5 MB.
- **Symptoms:** uploads of 4.5-5 MB fail with a Vercel-style 413, *only if* requests go through Vercel.
- **Diagnose:** devtools Network tab: the upload URL must be the **Render** host, not the Vercel domain.
- **Fix/Prevent:** static SPA; `VITE_API_BASE_URL` points at Render; no rewrites/proxy to the API (ADR 001/006). The app's own 413 carries code `payload_too_large`.

### 6. Render cold starts [docs]
- **Root cause:** free web services sleep after 15 idle minutes and take about a minute to wake.
- **Symptoms:** first request after idle is slow; the UI shows "Waking the server" and then succeeds; a request over 75 s shows a timeout error.
- **Reproduce:** wait 15+ minutes, load the site, watch Render's event log.
- **Mitigation, not prevention:** the UI's waking state and 75 s client timeout. The 3-day keep-alive job **cannot** keep the instance awake; that needs a paid plan.

### 7. Render ephemeral filesystem and restarts [repro]
- **Root cause:** disk is wiped on restart/deploy; instances can restart at any time.
- **Symptoms:** an in-flight OCR job vanishes: polling returns 404 `job_not_found`; the UI shows an error with "Try another photo".
- **Design:** nothing important is on disk: images are never stored, jobs are in memory, data lives in Postgres.
- **Reproduce:** restart the service while a job runs.

### 8. OCR processing exceeding request timeouts [design]
- **Root cause:** a synchronous OCR call could exceed the platform's request timeout at 0.1 CPU.
- **Avoided by:** upload returns `202` immediately and the client polls; a hard 45 s pipeline deadline ends the job as `failed`/`ocr_timeout`.
- **Tests:** `test_pipeline_respects_the_overall_deadline`, `test_ocr_failures_become_clean_job_errors`, `test_timeout_kills_tesseract_and_raises`.
- **Diagnose:** run `smoke_test.py`; it prints the real OCR seconds.

### 9. Supabase connection exhaustion [design]
- **Root cause:** many workers/threads each holding a connection overwhelm a small Postgres.
- **Symptoms:** 503 `db_unavailable` after a 5 s wait; Supabase reports too many connections.
- **Design:** one process, pool max 4 (`DB_POOL_MAX`), 5 s acquire timeout, transaction-mode pooler, `check_connection` drops dead connections.
- **Reproduce (failure path):** `test_database_outage_is_a_503_and_health_still_works`. True pool exhaustion under load was **not** load-tested.
- **Fix:** keep `DB_POOL_MAX` small, use the pooler URL, scale the DB plan, not the pool.

### 10. Supabase project pausing [docs]
- **Root cause:** free projects pause after about a week of inactivity.
- **Symptoms:** `/health` is 200 but `/health/ready` and all data calls return 503 `db_unavailable`.
- **Diagnose:** `curl .../api/v1/health/ready`; the dashboard shows "Paused".
- **Fix:** restore the project in the dashboard (data is retained, but not backed up).
- **Prevent:** the keep-alive workflow pings `/health/ready` (runs `select 1`). **Unverified** whether this resets Supabase's inactivity timer; check the dashboard after a week.

### 11. CORS misconfiguration [repro]
- **Root cause:** an origin in `CORS_ALLOW_ORIGINS` does not match the browser's `Origin` exactly (trailing slash, http vs https, preview URL, no redeploy).
- **Symptoms:** browser console "blocked by CORS policy" while `curl` works. Observed: configuring `https://app.example.com/` yields **no** `access-control-allow-origin` for `https://app.example.com`.
- **Diagnose:** `curl -i -X OPTIONS $API/api/v1/receipts -H "Origin: https://<app>" -H "Access-Control-Request-Method: GET"`.
- **Fix:** exact origin, no trailing slash, redeploy Render.
- **Prevent:** startup now **rejects** trailing slashes and `*`, and accepts comma-separated or JSON lists (`test_config.py`, `test_http_hardening.py`).

### 12. Incorrect environment variables [repro]
- **Observed startup failures (all fail fast, none reach users):** `ENVIRONMENT=prod` -> `Input should be 'development', 'test' or 'production'`; `ENVIRONMENT=production` without DB/Supabase -> `missing required production settings: DATABASE_URL, SUPABASE_URL`; `MAX_UPLOAD_BYTES=5MB` -> `unable to parse string as an integer`; CORS with a trailing slash -> `CORS origins must not end with '/'`.
- **Symptoms on Render:** the deploy never becomes healthy; the reason is in the logs.
- **Frontend:** `VITE_*` values are baked in at **build** time; changing them needs a Vercel redeploy. A missing `VITE_API_BASE_URL` throws "VITE_API_BASE_URL is not set".
- **Prevent:** validated settings, `.env.example` files, the deployment checklist.

### 13. Database migration failures [repro]
- **Root causes:** SQL error mid-migration; editing an applied migration; running the dev shim on Supabase; two runners at once.
- **Guards (all tested):** a failing migration rolls back completely and records nothing; an edited applied migration is refused (`modified after being applied`); an advisory lock serialises runners.
- **Diagnose:** `select * from public.schema_migrations;`.
- **Fix:** forward-only: add a new migration. **Never** pass `--dev-shim` to Supabase (it would create roles and default privileges Supabase already manages).

### 14. Storage permission failures [design]
- **Status:** not applicable. The app uses **no Supabase Storage**: receipt images are processed in memory and discarded (ADR 001).
- **If Storage is added later:** buckets need explicit per-user policies; test them like the table RLS tests.

### 15. RLS blocking legitimate operations [repro/docs]
- **Root cause:** RLS applies to roles without `BYPASSRLS`. If `DATABASE_URL` used a browser-style role (`authenticated`) instead of the privileged backend role, reads return nothing and function calls fail.
- **Symptoms:** empty receipt lists for the owner; `permission denied for function save_split`.
- **Reproduce:** `act_as(conn, "authenticated", user)` in `tests/db/test_rls_and_concurrency.py` shows exactly this.
- **Diagnose:** `select current_user, rolbypassrls from pg_roles where rolname = current_user;`
- **Fix:** use the backend (postgres-level) pooler credentials. Whether Supabase's pooler user bypasses RLS is **[docs]: confirm with the query above on first deploy**.
- **Prevent:** `smoke_test.py` exercises create/split/read end to end.

### 16. Incorrect monetary values caused by parsing [repro]
- **Root causes:** OCR misreads digits (`1,OO4.OO`), drops decimal points, picks the wrong total, mixes tax-inclusive prices.
- **Symptoms:** `totals_mismatch` / `multiple_totals` / `digit_corrected` warnings in the review step; the live total differs from the printed one.
- **Guards:** the draft is advisory; the user confirms; the server re-parses with a strict integer parser (no floats, ASCII digits, no implicit rounding) and recomputes the total; a mismatching `total` is a 422.
- **Tests:** parser cases, fuzz/round-trip properties, mutation-checked rules, `test_bad_receipts_are_rejected_with_specific_codes`.

### 17. Duplicate Giveaway transactions [repro]
- **Root causes:** double click, client retry, two tabs, network replay.
- **Guards:** required `Idempotency-Key`; replay returns the original result; `unique(split_id)` on the ledger; `unique(receipt_id)` on splits (409 `already_split`).
- **Tests:** `test_save_split_is_idempotent_and_never_double_deposits`, `test_same_idempotency_key_concurrently_creates_exactly_one_split`.

### 18. Concurrent updates causing inconsistent totals [repro]
- **Root cause:** read-modify-write of the balance under concurrent requests.
- **Guards:** `SELECT ... FOR UPDATE` on the box row, atomic `balance = balance + x`, append-only ledger with `balance_after`, deferred conservation triggers.
- **Tests:** 12-way concurrent deposits give a strictly increasing running balance `{2,4,...,24}` with no lost update (DB and HTTP levels).
- **Diagnose in production:** `select b.balance_minor, coalesce(sum(t.amount_minor),0) from giveaway_boxes b left join giveaway_transactions t on t.box_id=b.id group by b.id;` The two columns must match.
