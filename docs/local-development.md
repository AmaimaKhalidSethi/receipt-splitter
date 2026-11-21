# Local development

Requirements: Python 3.12, Node >= 22.22.2, Tesseract (`sudo apt install tesseract-ocr tesseract-ocr-eng`), PostgreSQL 16 (only for DB-backed work).

## A. Calculator only (no database, no accounts)
```bash
cd backend && python3.12 -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
cp .env.example .env && uvicorn app.main:app --reload --port 8000
cd ../frontend && cp .env.example .env.local && npm ci && npm run dev      # http://localhost:5173
```
The landing-page calculator works (public endpoint). Saving needs sign-in, see B.

## B. Full app with a free Supabase project (recommended for the UI)
1. Create a Supabase project, run the migrations with the **direct/session** URL (no `--dev-shim`):
   `python -m app.repositories.migrations --database-url "<URL>"`.
2. `backend/.env`: `DATABASE_URL` (pooler URL), `SUPABASE_URL`. `frontend/.env.local`: `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`.
3. Run both servers as in A; sign up in the UI.

## C. Backend against a local Postgres (no Supabase), for development and tests
```bash
createdb receipt_dev     # a local database you own
python -m app.repositories.migrations --database-url postgresql://postgres:postgres@127.0.0.1:5432/receipt_dev --dev-shim
export SUPABASE_URL=https://dev.supabase.local SUPABASE_JWT_SECRET=$(python -c "import secrets;print(secrets.token_urlsafe(48))")
export DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:5432/receipt_dev
python scripts/dev_token.py --secret "$SUPABASE_JWT_SECRET" --supabase-url "$SUPABASE_URL"   # prints user SQL + token
psql "$DATABASE_URL" -c "<the printed insert>"
uvicorn app.main:app --port 8000 &
python scripts/smoke_test.py --base-url http://127.0.0.1:8000 --token "<printed token>"
```
`--dev-shim` and `dev_token.py` are for local databases only. The UI cannot sign in without a real Supabase project (supabase-js talks to it).

## Tests
See `docs/testing.md`. Set `TEST_DATABASE_ADMIN_URL=postgresql://postgres:postgres@127.0.0.1:5432/postgres` so DB-backed tests run.
