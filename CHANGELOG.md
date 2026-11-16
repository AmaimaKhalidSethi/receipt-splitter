# Changelog

Format based on [Keep a Changelog](https://keepachangelog.com/). Versions follow semantic versioning.

## [Unreleased]

### Added
- Repository scaffold: `.gitignore`, ADR 001 recording the Phase 0 architecture decisions.
- Backend: FastAPI app factory, settings (pydantic-settings), `GET /api/v1/health`, explicit-origin CORS, docs disabled in production, ruff/mypy-strict/pytest tooling.
- Frontend: Vite + React + TypeScript + Tailwind SPA that checks API health and shows a cold-start "waking" state; Vitest + Testing Library tests.
- CI: GitHub Actions for backend and frontend with SHA-pinned actions and no secrets.

### Security
- Dev-only `minimatch` override to 11.0.5 in the frontend to clear a moderate advisory (DoS via globparts amplification) pulled in through ESLint and typescript-eslint. Affects lint tooling only; nothing ships to the browser.
