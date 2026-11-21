# Frontend architecture

React 19 + Vite + TypeScript + Tailwind 4, a static SPA on Vercel. No SSR and no server functions, so
uploads go **browser -> FastAPI directly** and can never hit Vercel's 4.5 MB function-body limit (ADR 001).

## Component hierarchy
```
App
 AuthProvider (Supabase session, sign in/up/out)
  Routes (hash router: / /signin /new /history /giveaway)
   Layout (skip link, nav, auth button, server status footer)
    Landing ........ live Demo calculator (calls POST /splits/calculate, debounced)
    SignIn
    RequireAuth (UX gate only; the API enforces auth on every request)
      NewReceipt (useReducer wizard)
        UploadStep -> ProcessingStep (useJobPolling) -> ReviewStep -> ParticipantsStep (useCalculation) -> ResultStep
      History (usePagedList)     Giveaway (balances + usePagedList transactions)
 ui.tsx: Button, TextField, Alert, Card, Money, Empty, Spinner, StepIndicator     GiveawayJar (decorative SVG)
```

## State: what lives where
| Data | Where | Why |
|---|---|---|
| Session / access token | Supabase client (read at request time) | supabase-js refreshes it; no registration race |
| OCR draft, edits, participant names, wizard step | React state (`useReducer` / `useState`) | transient and **untrusted**; lost on refresh by design |
| Confirmed receipts, splits, balances, history | **Backend only** (re-fetched, never cached as truth) | authoritative, owner-scoped, immutable |
| Idempotency keys | `useRef` per review/save session | retries after a failure reuse the key, so nothing is saved twice |

**The client never dictates money.** Amounts are strings. The review form shows a *preview* using bigint minor units
(`lib/money.ts`, mirrors the backend's strict parser); the server re-parses and recomputes everything, and `total` is sent
only as a typo guard that must match. Split amounts are never sent at all: `POST /splits/save` carries names and a policy.
The landing demo and the participants preview call the real `/splits/calculate` endpoint instead of re-implementing the maths.

## Frontend vs backend validation
Frontend checks (file type/size, amount format, required fields) exist for **fast feedback and accessibility only**. Every one is
re-enforced by the server (`validate_image`, strict money parser, Pydantic models, DB constraints). The tests prove the
frontend never relies on being the only gate (e.g. it still handles 413/415/422 responses from a server that disagrees).

## Accessibility
Labelled inputs with `aria-invalid` + `aria-describedby` errors, `role="alert"` for errors and `role="status"` / `aria-live`
for progress and results, a skip link, landmarks, `aria-current` on navigation and steps, visible focus rings,
`prefers-reduced-motion` support, decorative SVG hidden from assistive tech, tables with captions.

## Visual design
Graphite surfaces, warm off-white text, serif display headings, tabular monospaced figures for money, and a single
brass accent reserved for the Giveaway Box (the leftover change rendered as a coin jar). Teal confirms, rose errors.
System font stacks only, so there are no third-party font requests.

## Security notes
- Only public values in `VITE_*`: API base URL, Supabase URL, Supabase **anon** key. Verified: the production bundle contains no
  `service_role`/DB-URL strings.
- React escapes all output; there is no `dangerouslySetInnerHTML`.
- CSV export neutralises formula injection (`=`, `+`, `-`, `@`, tab) in user-typed names.
- Errors shown to users come from a fixed map or the server's non-echoing messages; raw exceptions are never displayed.
- The SPA sends the bearer token in the `Authorization` header (no cookies), so there is no CSRF surface.
