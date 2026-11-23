# Receipt Splitter & Giveaway Box

Upload a receipt, read it with OCR, check what was found, and split the total among participants. Whatever cannot be divided evenly
goes into a transparent **Giveaway Box** ledger, so no paisa disappears into rounding.

> **Status: release candidate `v1.0.0-rc.2`.** All nine build phases are implemented and verified **locally** (413 backend + 73 frontend
> tests; full stack smoke-tested with real PostgreSQL and Tesseract). It has **not been deployed** to Render/Vercel/Supabase and CI has not yet
> run on GitHub: do both, then tag `v1.0.0`. See [Known limitations](#known-limitations).

## Problem
1,004 PKR among 3 people is 334.666... each. Floating-point rounding loses or invents money. Here all money is **integer minor units**, so
`total = share x participants + remainder` always holds and the remainder is routed somewhere visible, never lost.

## Key features
- Receipt upload (JPEG/PNG/WebP, 5 MB) -> OCR -> **editable draft** -> user confirms -> server recomputes everything
- Integer-only financial engine with per-currency minor units (PKR/USD enabled; JPY 0-decimal and KWD 3-decimal supported but disabled)
- Pluggable remainder policies: `giveaway_box` (default) and `round_robin`
- Giveaway Box dashboard with an append-only transaction history
- Hostile-input hardening: upload validation (magic bytes, decompression bombs, EXIF stripping), auth/BOLA protection, idempotency, rate limits
- Honest UX for free-tier hosting: cold-start "waking the server" state, poll-based OCR, clear error states
- CSV export (spreadsheet-formula-injection safe)

## Architecture
```mermaid
flowchart LR
  B[React SPA<br/>Vercel] -- "Bearer JWT, uploads direct" --> API
  B -- auth --> S[(Supabase<br/>Auth + Postgres)]
  subgraph R[Render free, Docker]
    API[FastAPI modular monolith] --> OCR[Tesseract]
  end
  API -- "atomic SQL functions" --> S
```
Details, sequence diagram, trust boundaries and failure handling: [`docs/architecture.md`](docs/architecture.md). Decisions: [`docs/adr/`](docs/adr/).

## Technology
| Layer | Choice |
|---|---|
| Frontend | React 19, Vite 8, TypeScript 6.0, Tailwind 4, supabase-js |
| Backend | Python 3.12, FastAPI, Pydantic 2, psycopg 3 (pool), Pillow, Tesseract |
| Data | PostgreSQL 16 (Supabase): BIGINT minor units, CHECKs, deferred triggers, RLS |
| Tests | Pytest + Hypothesis, Vitest + Testing Library; mypy strict, ruff (incl. bandit rules), ESLint |
| CI/CD | GitHub Actions (SHA-pinned actions), Render Blueprint, Vercel |

Versions are exact-pinned and were at least 14 days old when chosen (one documented dev-only override; see CHANGELOG).
TypeScript is held at 6.0.3 because typescript-eslint 8 does not yet support TypeScript 7.

## Project structure
```
backend/   app/{api,core,schemas,services/{financial_engine,ocr,receipt_parser},repositories}  migrations/  scripts/  tests/  Dockerfile
frontend/  src/{components,hooks,lib,pages,services,types,wizard}  tests/  vercel.json
docs/      architecture, security, api, database, ocr-pipeline, frontend, testing, DEPLOYMENT, breakage-matrix, production-grade, research, adr/
render.yaml   .github/workflows/{ci,keepalive}.yml
```

## Quick start
Full instructions (three modes) in [`docs/local-development.md`](docs/local-development.md).
```bash
cd backend && python3.12 -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
cp .env.example .env && uvicorn app.main:app --reload --port 8000          # http://localhost:8000/docs
cd frontend && cp .env.example .env.local && npm ci && npm run dev          # http://localhost:5173
```
Saving receipts needs PostgreSQL + a Supabase project (accounts); the home-page calculator works without them.

## Environment variables
| Variable | Where | Purpose |
|---|---|---|
| `ENVIRONMENT` | backend | `development`/`test`/`production` (production refuses to start without DB + Supabase config; hides `/docs`) |
| `DATABASE_URL`, `DB_POOL_MAX` | backend | Postgres (Supabase transaction pooler in production), small pool |
| `SUPABASE_URL`, `SUPABASE_JWT_SECRET` | backend | JWT verification (JWKS; secret only for legacy HS256 projects) |
| `CORS_ALLOW_ORIGINS` | backend | exact origins, comma-separated or JSON; no `*`, no trailing slash |
| `MAX_UPLOAD_BYTES`, rate-limit and OCR settings | backend | see `backend/app/core/config.py` |
| `VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` | frontend | **public** build-time values; never secrets |

## Testing
```bash
export TEST_DATABASE_ADMIN_URL=postgresql://postgres:postgres@127.0.0.1:5432/postgres    # superuser of a LOCAL postgres
cd backend && ruff check . && ruff format --check . && mypy app tests && pytest -q -W error --cov=app --cov-fail-under=92
cd ../frontend && npm run typecheck && npm run lint && npm test && npm run build
```
Strategy, mutation checks and known gaps: [`docs/testing.md`](docs/testing.md).

## API
Base `/api/v1`; money as decimal strings; `Idempotency-Key` on creating requests. Reference and examples: [`docs/api.md`](docs/api.md).
`POST /receipts/upload` (202 + job) -> `GET /receipts/jobs/{id}` -> `POST /receipts/confirm` -> `POST /splits/save` -> `GET /giveaway-box`.

## Security
Threat table, control placement and insecure-vs-secure examples: [`docs/security.md`](docs/security.md). Highlights: strict upload pipeline,
local JWT verification with attack tests, owner-scoped queries plus RLS, DB-enforced money invariants, idempotent atomic writes, fixed
non-echoing errors, production fail-fast config. Several real defects were found by the tests and fixed (listed in `docs/testing.md`).
Report vulnerabilities per [`SECURITY.md`](SECURITY.md).

## Deployment
Vercel + Render + Supabase, all free tiers: [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) (step by step, checklist), failure analysis in
[`docs/breakage-matrix.md`](docs/breakage-matrix.md), and what "production-grade" would require in [`docs/production-grade.md`](docs/production-grade.md).

## Known limitations
- **Free-tier infrastructure is not production-grade**: Render sleeps after 15 idle minutes (about a minute to wake) and has 0.1 CPU; Supabase Free pauses
  after a week and has no backups; one instance, no SLA; in-memory rate limiter and OCR queue.
- **Not yet deployed or CI-verified remotely.** Docker image not built in the build sandbox; several platform facts are marked unverified.
- **OCR was tested on synthetic receipts only.** Real thermal-paper photos will be worse; the review step and warnings exist for that reason.
  Tesseract latency on 0.1 CPU is unmeasured: run `scripts/smoke_test.py` after deploying.
- English/Latin-digit receipts; PKR and USD enabled; equal splits only (unequal/item-based splitting is designed for, not built).
- **No screenshots or real-browser E2E**: no browser was available in the build environment. Capture screenshots locally (run both servers, open
  http://localhost:5173) and add them under `docs/screenshots/`. Flow tests use Testing Library with a fake server.

## Future improvements
Item-based and unequal splits, multi-currency receipts, receipt history details view, Playwright E2E, real-receipt OCR corpus and accuracy
benchmarks, vision-API adapter behind `OCREngine`, shared rate limiter/queue (Redis), observability, account deletion flow.

## License
MIT, see [`LICENSE`](LICENSE).
