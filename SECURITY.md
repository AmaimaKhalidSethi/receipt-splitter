# Security policy

This is a portfolio project, but it is built and tested like a real one. See `docs/security.md` for the threat model.

## Reporting a vulnerability
Please **do not open a public issue**. Use GitHub's private vulnerability reporting ("Security" tab > "Report a vulnerability")
on this repository. Include steps to reproduce, the affected endpoint or file, and the impact. Expect an acknowledgement within a
few days (best effort; this is a student project, not a supported product).

## Scope
In scope: the FastAPI backend, SQL migrations/RLS, the React frontend, the CI/deployment configuration.
Out of scope: third-party platforms (Render, Vercel, Supabase) and denial-of-service against free-tier infrastructure.

## Known limitations
Rate limiting is per process; the free-tier deployment has no WAF, backups or SLA; real-receipt OCR accuracy is untested at scale.
See `docs/production-grade.md`.

## If a secret is committed
Rotate it immediately (Supabase DB password / keys, Render env vars). Deleting the file in a later commit does **not** remove it from
Git history; clean the history only after rotating.
