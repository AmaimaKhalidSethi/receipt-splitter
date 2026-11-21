# ADR 007: Deployment topology and operations

- Status: Accepted
- Date: 2026-11-17

## Decisions
1. Vercel (static SPA) + Render free Docker web service + Supabase Free, as in ADR 001. Browser -> API directly.
2. Docker image installs Tesseract and **verifies it at build time**; one uvicorn worker; non-root user; `$PORT` honoured.
3. Migrations are run manually from a developer machine (Render free has no pre-deploy hook); the runner is idempotent and checksummed.
4. `/health` (liveness, no DB) and `/health/ready` (`select 1`, rate limited) are separate; a 3-day scheduled job calls readiness.
5. `TRUSTED_PROXY_HOPS` defaults to 0 (safe over-limiting) until the proxy chain is verified.
6. Config is validated at startup (fail fast); CORS accepts a comma list but rejects `*` and trailing slashes.

## Consequences
- Cold starts and Supabase pausing are mitigated, not eliminated (see `docs/production-grade.md`).
- The first real deployment must run `scripts/smoke_test.py` and the checklist in `docs/DEPLOYMENT.md`; several facts there are marked unverified.
