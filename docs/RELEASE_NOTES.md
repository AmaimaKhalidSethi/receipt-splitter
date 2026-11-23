# Release notes: v1.0.0-rc.2 (supersedes rc.1)

rc.2 is rc.1 plus the automated security audit (`docs/audit-2026-11-23.md`): a ReDoS fix in the OCR parser, secret-leak and
anonymous-upload hardening, a stricter frontend CSP, and dependency patch updates.


**Why a release candidate:** the release checklist requires the remote repository to be up to date, CI to pass on GitHub, README instructions
to work, and deployment instructions to be accurate. Everything possible was verified locally; the rest needs your accounts.
After CI is green and the deployment checklist (`docs/DEPLOYMENT.md`) passes: `git tag -a v1.0.0 -m "v1.0.0" && git push origin v1.0.0`.

## Implemented features
Upload -> OCR -> review -> confirm -> split -> Giveaway Box, with history, CSV export, accounts, idempotent retries, and hardened input handling.

## Security improvements
See `docs/security.md`. Key controls: upload pipeline, JWT attack tests, BOLA protection (tested), mass-assignment protection, injection/XSS tests,
RLS and least-privilege grants, DB-enforced money invariants, concurrency-safe ledger, rate limits, resource caps, fail-fast production config.

## Tests executed (local sandbox, final run)
| Suite | Result |
|---|---|
| Backend: ruff, ruff format, mypy strict | clean |
| Backend: pytest (financial engine, OCR, DB, API, contract) | **413 passed**, coverage 96.1% (floor 92%), real PostgreSQL 16 and Tesseract 5.3.4 |
| Frontend: tsc, ESLint | clean |
| Frontend: Vitest | **73 passed** |
| Frontend: production build | success, JS 135 KB gzipped, no secrets in bundle |
| `npm audit` (all deps) | 0 vulnerabilities |
| Real-stack smoke test (uvicorn + Postgres + Tesseract + JWT) | all checks passed |
| Fresh-clone verification of README steps | passed (see final summary) |

## Important commits
See `git log --oneline --first-parent` (one merge per phase: financial-engine, database, ocr, api, frontend, integration-tests, deployment, portfolio).

## Deployment status
Configuration files written and statically validated; Docker steps replayed in a clean environment. **Not deployed; Docker image not built; CI not run remotely.**

## Known limitations and future work
README sections "Known limitations" and "Future improvements"; `docs/production-grade.md`.
