# Verification checklist (run these locally after extracting the bundle)

Prerequisites: Git, Python 3.12, Node >= 22.22.2, Tesseract (`tesseract-ocr tesseract-ocr-eng`), PostgreSQL 16 running locally.

```bash
# 0. restore the repository with full history
git clone receipt-splitter.bundle receipt-splitter && cd receipt-splitter
git log --oneline --first-parent | head -12        # one merge commit per phase
git status --short                                  # must print nothing

# 1. backend: lint, types, all tests with real Postgres + Tesseract, coverage floor
cd backend && python3.12 -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
export TEST_DATABASE_ADMIN_URL=postgresql://postgres:postgres@127.0.0.1:5432/postgres     # superuser of a LOCAL postgres
export REQUIRE_DB=1 REQUIRE_TESSERACT=1                                                       # fail instead of skip
ruff check . && ruff format --check . && mypy app tests
pytest -q -W error --cov=app --cov-fail-under=92                                              # expect 413 passed

# 2. frontend
cd ../frontend && npm ci && npm run typecheck && npm run lint && npm test && npm run build    # expect 73 passed
npm audit

# 3. financial engine only (no services needed)
cd ../backend && pytest -q tests/financial_engine                                             # expect 85 passed

# 4. real-stack smoke test (see docs/local-development.md section C for the exact commands)
python scripts/smoke_test.py --base-url http://127.0.0.1:8000 --token "<dev token>"          # expect ALL CHECKS PASSED

# 5. push to GitHub (create an EMPTY repository first)
cd .. && git remote add origin <YOUR-REPO-URL> && git push -u origin main && git push origin --tags
```
After the push: confirm the **CI** workflow is green on GitHub, then follow `docs/DEPLOYMENT.md`.
