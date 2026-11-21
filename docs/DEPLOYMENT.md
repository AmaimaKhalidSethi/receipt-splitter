# Deployment guide (free student deployment)

Topology: **Vercel** (static SPA) -> browser calls **Render** (FastAPI + Tesseract, Docker) directly -> **Supabase** (Postgres + Auth).
Files: `render.yaml`, `backend/Dockerfile`, `frontend/vercel.json`, `.github/workflows/keepalive.yml`.

> **Honesty box.** The configuration files were validated (YAML/JSON parse, Docker steps replayed in a clean environment, full
> stack smoke-tested locally), but **no real deployment was performed** from the build sandbox, and `docker build` was not run.
> Treat the first deploy as a test: use the verification checklist and the breakage matrix.

## 0. Prerequisites
GitHub repository with this code; accounts on Supabase, Render and Vercel (free tiers); Python 3.12 locally for migrations.

## 1. Supabase (database + auth)
1. Create a project. Choose a region near your Render region. Keep the database password in a password manager.
2. **Connection strings** (Dashboard > *Connect*): copy them from the dashboard, do not hand-edit.
   - **Migrations:** *Direct* or *Session pooler* string (port 5432).
   - **App runtime (`DATABASE_URL`):** *Transaction pooler* string (port 6543). The app already sets `prepare_threshold=None`
     for it. Prefer the pooler hosts over the direct host, since direct connections are IPv6-only unless you buy the add-on
     (verify in the dashboard whether your Render region can reach it).
3. **Run migrations once, from your machine** (Render's free plan has no pre-deploy hook):
   ```bash
   cd backend && source .venv/bin/activate
   python -m app.repositories.migrations --database-url "<DIRECT-or-SESSION-URL>"     # NO --dev-shim on Supabase!
   ```
   It is idempotent: re-running prints "nothing (already up to date)". Migrations are forward-only; fix mistakes with a new migration.
4. **Auth:** Authentication > Providers: enable Email. For a demo you may disable "Confirm email". Set *Site URL* to your Vercel URL.
5. **JWT keys:** Dashboard > Settings > JWT Keys. New projects use asymmetric signing keys (the backend verifies via JWKS).
   A legacy HS256 project needs `SUPABASE_JWT_SECRET` on Render as well. Check which one you have.
6. Never put the `service_role` key or DB password in the frontend. The frontend needs only the project URL and the **anon** key.

## 2. Render (backend)
1. New > Blueprint > pick the repo (it reads `render.yaml`).
2. Fill the `sync: false` variables:
   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | transaction-pooler URL from step 1.2 |
   | `SUPABASE_URL` | `https://<project-ref>.supabase.co` |
   | `CORS_ALLOW_ORIGINS` | `["https://<your-app>.vercel.app"]` (JSON list, https, no wildcard). Fill after step 3, then redeploy |
   | `SUPABASE_JWT_SECRET` | only for legacy HS256 projects |
3. `ENVIRONMENT=production` makes the app **refuse to start** if `DATABASE_URL`/`SUPABASE_URL` are missing or CORS origins are not https.
4. Deploy; open Logs. First boot should show `Uvicorn running`. `GET https://<service>.onrender.com/api/v1/health` -> `{"status":"ok",...}`.
5. `TRUSTED_PROXY_HOPS` stays `0` until you verify how many proxies precede the app; a wrong value of 1+ can make all users share one
   rate-limit bucket. With 0 the unauthenticated calculator limit is shared (safe, just stricter); logged-in limits are per user.
6. Logs are plain stdout (Render > Logs). The app logs errors without request bodies, tokens or connection strings.

## 3. Vercel (frontend)
1. New Project > import the repo > **Root Directory: `frontend`** (framework: Vite; `vercel.json` supplies the commands).
2. Environment variables (all public by design):
   `VITE_API_BASE_URL=https://<service>.onrender.com`, `VITE_SUPABASE_URL=https://<ref>.supabase.co`, `VITE_SUPABASE_ANON_KEY=<anon key>`.
3. Deploy. Copy the production URL into Render's `CORS_ALLOW_ORIGINS` and Supabase's *Site URL*, then redeploy Render.
   Preview deployments have different URLs; they will be blocked by CORS unless added (deliberately: no wildcard).
4. HTTPS and HSTS are automatic. Security headers/CSP come from `vercel.json`. Its CSP allows `*.onrender.com` and `*.supabase.co`;
   tighten both to your exact hosts once known. Rollback: Vercel > Deployments > Promote a previous deployment.

## 4. Verify the deployment
Get a test user's access token (create a throwaway account in the UI first):
```bash
curl -s "$SUPABASE_URL/auth/v1/token?grant_type=password" -H "apikey: $ANON_KEY" -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"..."}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])"
python backend/scripts/smoke_test.py --base-url https://<service>.onrender.com --token "$TOKEN"
```
The smoke test checks health, auth, readiness (DB), the financial engine, **real OCR with timing**, confirm, split and the Giveaway Box.
It prints the real OCR latency on Render's 0.1 CPU, which resolves the main unmeasured assumption from Phase 0.
If OCR is too slow, keep the poll-based flow (it already is) and consider a paid instance or an external vision API behind `OCREngine`.

### Checklist
- [ ] `/api/v1/health` 200 and `/api/v1/health/ready` 200 (DB reachable)
- [ ] `/docs` and `/openapi.json` return 404 (production)
- [ ] Browser: sign up, sign in, upload, review, confirm, split, Giveaway Box shows the deposit, refresh keeps data
- [ ] Browser devtools: no CORS errors; responses carry security headers; no secrets in the JS bundle or network calls
- [ ] Wrong-origin request is blocked (`curl -H "Origin: https://evil.example" -X OPTIONS ...` has no `access-control-allow-origin`)
- [ ] Supabase: RLS shows enabled on all tables (Table Editor > each table); Security Advisor has no critical findings
- [ ] Render service sleeps and wakes (UI shows "waking the server", then succeeds)
- [ ] `smoke_test.py` passes; note the OCR latency
- [ ] GitHub repo variable `API_URL` is set so the keep-alive job runs; confirm Supabase does not show the project as paused after a week

## 5. Operations
- **Updates:** push to `main` -> Render and Vercel redeploy. Run new migrations manually *before* deploying code that needs them.
- **Backups:** Supabase Free has none you can rely on. Export data periodically (`pg_dump` via the session pooler). See `docs/production-grade.md`.
- **Secrets rotation:** rotate DB password / keys in Supabase, update Render env vars, redeploy. If a secret was committed, rotate first,
  then clean history (deleting the file in a later commit does not remove it from history).
