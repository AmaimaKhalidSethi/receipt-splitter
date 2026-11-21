# ADR 006: Frontend design

- Status: Accepted
- Date: 2026-11-17

## Decisions
1. Hash router (5 views) instead of react-router: one less dependency to audit, no server rewrite rules needed.
2. Wizard state in a reducer; the browser holds only untrusted drafts. The server is the source of truth for money.
3. The API client reads the Supabase session at request time. (An earlier registration-based design raced with
   child effects; tests caught it.)
4. Live previews call the real `/splits/calculate` instead of duplicating the algorithm in TypeScript.
5. Bigint minor units for the review form's *display-only* preview; strict parsing identical to the backend.
6. Tailwind v4 theme tokens; one accent colour (brass) reserved for the Giveaway Box.

## Alternatives considered
- Next.js: see ADR 001. react-router/TanStack Query: useful but unnecessary for this size.
- Duplicating split maths in the client: rejected, two implementations can drift and the client is not trusted.

## Consequences
- Refreshing the page mid-wizard loses the draft (by design: nothing untrusted is persisted).
- Playwright E2E is not included (browser binaries are unavailable in the build sandbox); flow tests use Testing Library
  with a faithful fake server instead. Real-browser E2E is listed as future work.
