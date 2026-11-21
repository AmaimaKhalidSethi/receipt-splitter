# Contributing

Small, reviewable changes with tests. Workflow: branch from `main` (`feature/*`, `fix/*`, `security/*`, `docs/*`), commit with
[Conventional Commits](https://www.conventionalcommits.org/) (`feat(scope): ...`), open a PR; CI must be green.

Before pushing run the commands in `docs/testing.md` (backend: ruff, mypy, pytest with coverage; frontend: typecheck, lint, test, build).
Rules that protect users: no floats for money, no secrets in git, no weakening of a security test without an ADR, and update docs
when behaviour, endpoints, schema or environment variables change. Architectural decisions go in `docs/adr/`.
