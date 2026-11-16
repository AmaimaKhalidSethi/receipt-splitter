# Receipt Splitter & Giveaway Box

Upload a receipt, extract it with OCR, split the total among participants, and route every leftover
minor currency unit into a transparent **Giveaway Box** ledger.

> **Status: Phase 1 of 9 (development environment).** The repository currently contains a working
> FastAPI backend skeleton and a Vite/React frontend skeleton that talks to it. The financial engine,
> OCR, database, auth and the real UI are **not built yet**. See [Roadmap](#roadmap).

## Problem

Splitting a bill rarely divides evenly. 1,004 PKR among 3 people is 334.666... each. Rounding in floating
point loses or invents money. This project does the maths in **integer minor units** (paisa) so that
`total = share * participants + remainder` always holds, and the remainder goes to the Giveaway Box
instead of disappearing.

## Architecture (target design, see [ADR 001](docs/adr/001-phase0-architecture-baseline.md))

```
Browser (React SPA, Vercel)
   |  login ---------------------------> Supabase Auth (JWT)
   |  POST /api/v1/receipts/upload (<= 5 MB, direct to API, CORS-locked)
   v
FastAPI (Render, Docker)
   |-- api/             routers, auth dependency, rate limiting
   |-- core/            config, security, limits
   |-- services/
   |     |-- ocr/               OCREngine interface -> Tesseract adapter
   |     |-- receipt_parser/    untrusted OCR text -> draft receipt
   |     '-- financial_engine/  pure integer money maths (no I/O)
   '-- repositories/  --------------> Supabase Postgres (BIGINT minor units, constraints, RLS)
```

Receipt images are processed in memory and **never stored**. OCR output is untrusted: the user must
confirm it, and the server recomputes the split. The client never supplies authoritative amounts.

## Tech stack

| Layer | Choice | Version |
|---|---|---|
| Frontend | React, Vite, TypeScript, Tailwind CSS | 19.3, 8.3, 6.0, 4.3 |
| Backend | Python, FastAPI, Pydantic | 3.12, 0.162, 2.14 |
| Tests | Pytest, Vitest + Testing Library | 9.2, 5.1 |
| Quality | Ruff (incl. security rules), mypy strict, ESLint, typescript-eslint | |
| CI | GitHub Actions (SHA-pinned actions) | |
| Planned | Tesseract OCR, Supabase Postgres + Auth, Hypothesis | Phases 2-5 |

TypeScript is held at 6.0.3 because typescript-eslint 8 does not yet support TypeScript 7.

## Project structure

```
backend/   FastAPI app (app/api, core, models, schemas, services, repositories) + tests
frontend/  Vite SPA (src/components, hooks, lib, services, types) + tests
docs/adr/  Architecture decision records
.github/   CI workflow
```

## Local setup

Requirements: Python 3.12, Node >= 22.22.2.

**Backend** (http://localhost:8000):

```bash
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

**Frontend** (http://localhost:5173), in a second terminal:

```bash
cd frontend
cp .env.example .env.local
npm ci
npm run dev
```

The page should show "Server online" once the backend is running.

### Environment variables

| Variable | Where | Purpose |
|---|---|---|
| `ENVIRONMENT` | backend | `development`, `test` or `production` (production disables `/docs`) |
| `CORS_ALLOW_ORIGINS` | backend | JSON list of allowed origins. `*` is rejected at startup |
| `MAX_UPLOAD_BYTES` | backend | Application upload cap, default 5 MB |
| `VITE_API_BASE_URL` | frontend | Backend base URL. Public: never put secrets in `VITE_*` |

Real `.env` files are git-ignored. Only `.env.example` files with placeholders are committed.

## Testing

```bash
# backend (from backend/, venv active)
ruff check . && ruff format --check . && mypy app tests && pytest -q

# frontend (from frontend/)
npm run typecheck && npm run lint && npm test && npm run build
```

## API (current)

| Method | Path | Auth | Response |
|---|---|---|---|
| GET | `/api/v1/health` | none | `{"status": "ok", "version": "0.1.0"}` |

## Security (implemented so far)

- CORS uses an explicit origin allow-list; wildcard origins are rejected at startup; credentials are disabled (Bearer tokens, not cookies).
- Interactive API docs are disabled when `ENVIRONMENT=production`.
- Dependencies are exact-pinned and were at least 14 days old when chosen (one dev-only override, see CHANGELOG). `npm audit` is part of CI.
- Secrets are never committed; CI uses no secrets and read-only permissions.

Upload hardening, auth, rate limiting, RLS and the financial invariants arrive in later phases.

## Known limitations

- Free-tier hosting is planned: the backend will sleep after 15 idle minutes (about a minute to wake), and Supabase Free pauses after a week of inactivity and has no backups. This is a student deployment, not production-grade infrastructure.
- Tesseract timing on Render's 0.1 CPU has not been measured yet.

## Roadmap

- [x] Phase 0: research and architecture
- [x] Phase 1: development environment
- [ ] Phase 2: financial engine (integer minor units, property-based tests)
- [ ] Phase 3: database schema, migrations, RLS
- [ ] Phase 4: OCR pipeline
- [ ] Phase 5: secure API
- [ ] Phase 6: frontend
- [ ] Phase 7: integration and security testing
- [ ] Phase 8: deployment
- [ ] Phase 9: portfolio polish (screenshots, final docs)
