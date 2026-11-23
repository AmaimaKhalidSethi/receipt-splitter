# Changelog

Format based on [Keep a Changelog](https://keepachangelog.com/); versions follow semantic versioning.

## [1.0.0-rc.2] - 2026-11-23

Automated security audit (see `docs/audit-2026-11-23.md`). Backend tests 352 -> 413.

### Security
- **Fixed ReDoS in the receipt parser** (high): the amount regex backtracked cubically on attacker-controlled OCR text (400 digits = 5 s,
  800 digits > 15 s, 4,000 digits effectively a hang of the single OCR worker). Amounts are now extracted by a linear backward scan, input is
  capped (200 chars/line, 400 lines), and a differential test (45,000 random strings) pins behaviour to the original regex semantics.
- **Fixed secret leakage in startup errors** (high in production): pydantic echoed the whole input dict (DB password, JWT secret) in validation
  errors; now `hide_input_in_errors=True`. `SUPABASE_JWT_SECRET` must be at least 32 characters.
- **Anonymous uploads no longer force body parsing**: `RequireBearerMiddleware` returns 401 before reading the multipart body.
- **Frontend CSP**: removed `style-src 'unsafe-inline'` (the source has no inline styles; a test guards this).
- Smoke-test script validates the URL scheme before `urlopen`; false-positive bandit finding annotated.

### Fixed
- Uppercase `RS` is now recognised as PKR; `Rs.1,200.00` / `RS12.50` (no space after the prefix) are parsed correctly.

### Changed
- Patch updates (all at least 14 days old): fastapi 0.162.2, pydantic 2.14.3, psycopg 3.3.8, hypothesis 6.170.15, ruff 0.17.4,
  supabase-js 2.119.0, tailwindcss and @tailwindcss/vite 4.3.5, vite 8.3.6.

## [1.0.0-rc.1] - 2026-11-17

First complete build. Verified locally; not yet deployed or run on GitHub Actions.

### Added
- **Financial engine:** integer minor units, currency registry with per-currency exponents (PKR/USD active; JPY, KWD structurally supported), strict
  amount parsing, equal split with `giveaway_box` and `round_robin` remainder policies, Hypothesis property tests, purity guard.
- **Database:** migrations with BIGINT money, CHECK constraints, deferred conservation triggers, append-only splits and ledger, atomic
  `create_receipt`/`save_split` functions with idempotency and locking, RLS with least-privilege grants, transactional checksummed migration runner.
- **OCR:** engine interface, Tesseract adapter (stdin, hard timeout), preprocessing, rotation-aware pipeline, receipt parser with warnings.
- **API:** receipts (upload/poll/confirm/list/get/delete), splits (calculate/save), Giveaway Box (balances/transactions), health and readiness.
- **Security:** upload validation, local JWT verification, owner-scoped repository, rate limiting, bounded request bodies, security headers,
  non-echoing error envelope, production fail-fast configuration.
- **Frontend:** React SPA with live calculator landing page, receipt wizard, Giveaway Box dashboard, history, accessible UI, CSV export.
- **Deployment:** Dockerfile (build-time Tesseract check), Render Blueprint, Vercel config, keep-alive workflow, smoke-test and benchmark scripts.
- **Docs:** architecture, security, API, database, OCR, frontend, testing, deployment, 18-item breakage matrix, production-grade comparison, ADR 001-007.

### Security
- Fixed (found by tests during development): EXIF/GPS surviving re-encode; body-limit abort reported as 400; decompression bombs reported as 422;
  lax coercion of `"3"` to an integer participant count; token-provider registration race in the SPA.
- Dev-only `minimatch` override to 11.0.5 in the frontend to clear a moderate advisory (DoS via globparts amplification) pulled in by ESLint tooling.
  It affects lint tooling only; nothing ships to the browser. Version is 11 days old at selection, an exception to the 14-day rule.

### Known issues
See README "Known limitations".
