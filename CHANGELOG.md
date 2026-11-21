# Changelog

Format based on [Keep a Changelog](https://keepachangelog.com/); versions follow semantic versioning.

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
