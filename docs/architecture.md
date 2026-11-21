# Architecture

## Deployment topology
```mermaid
flowchart LR
  B[Browser<br/>React SPA] -- static files --> V[Vercel]
  B -- "HTTPS + Bearer JWT<br/>(uploads go direct, max 5 MB)" --> R
  B -- sign in / up --> S
  subgraph R[Render free web service, Docker]
    API[FastAPI modular monolith<br/>1 worker] --> OCR[Tesseract via stdin]
  end
  API -- "SQL functions (transaction pooler)" --> PG
  subgraph S[Supabase]
    AUTH[Auth + JWKS]
    PG[(PostgreSQL<br/>RLS, constraints, ledger)]
  end
  API -. verify JWT locally .-> AUTH
  GH[GitHub Actions] -- keep-alive ping --> API
```

## Request lifecycle: from image to persisted split
```mermaid
sequenceDiagram
  participant U as User (browser)
  participant A as FastAPI
  participant O as OCR worker (1 thread)
  participant D as PostgreSQL
  U->>A: POST /receipts/upload (JWT, multipart)
  A->>A: body limit, auth, rate limit, validate image (magic bytes, size, bomb, re-encode)
  A->>O: queue job (bounded, per-user cap)
  A-->>U: 202 {job_id}
  loop poll
    U->>A: GET /receipts/jobs/{id}
    A-->>U: queued / processing / done + UNTRUSTED draft
  end
  U->>U: review and correct the draft
  U->>A: POST /receipts/confirm (Idempotency-Key)
  A->>A: strict parse, recompute total, compare typo guard
  A->>D: create_receipt() in one transaction
  U->>A: POST /splits/save (names, policy; Idempotency-Key)
  A->>A: split_equally() with remainder policy
  A->>D: save_split(): lock, split, participants, box deposit, ledger (one transaction)
  D-->>A: constraints and deferred triggers re-verify conservation
  A-->>U: 201 split + Giveaway Box balance
```

## Components and responsibilities
| Component | Responsibility | Must not |
|---|---|---|
| `frontend/` | presentation, client-side hints, preview via real API | decide money, hold secrets, trust OCR |
| `api/` + `core/` | HTTP, auth dependency, limits, error envelope, CORS, headers | contain business rules |
| `services/upload_validation` | decide whether bytes are an acceptable image | store files |
| `services/ocr` | image -> text lines + confidence (engine behind an interface) | interpret receipts |
| `services/receipt_parser` | text -> untrusted draft with warnings | finalise money or raise on garbage |
| `services/financial_engine` | integer money maths, currency exponents, remainder policies | import FastAPI, OCR or DB code (tested) |
| `repositories/` | the only code that talks to Postgres (parameterised, owner-scoped) | trust identifiers from the body |
| `migrations/` | schema, constraints, triggers, RLS, atomic write functions | be edited after being applied |

## Data flow and trust boundaries
Untrusted: the uploaded bytes, OCR text, every request body/header/query parameter, the draft, and the client-computed preview.
Trusted: the verified JWT subject, server-computed amounts, and the database constraints. Validation happens at each boundary:
frontend (hints only) -> ASGI middleware (size) -> Pydantic (shape, `extra=forbid`) -> strict money parser -> financial engine
(invariants) -> SQL CHECKs and deferred triggers (last line of defence).

## Failure handling
| Failure | Behaviour |
|---|---|
| OCR slow/crashes/unavailable | job `failed` with a code; UI offers retry or manual entry |
| Queue full | 429/503 `ocr_busy` + `Retry-After` |
| DB down/paused/pool exhausted | 503 `db_unavailable` (liveness still 200; readiness 503) |
| JWKS fetch fails | 503 `auth_unavailable` (fail closed, never 200) |
| Duplicate/concurrent submit | idempotency replay or 409 `already_split`; ledger never double-deposits |
| Process restart | in-flight jobs lost; client re-uploads; no data loss (nothing important is in memory or on disk) |
| Invariant violation (bug) | 500 generic message, logged; DB rejects the write |

## Technology decision matrix (platform facts verified 2026-11-15; see `docs/research.md`)
| Decision | Chosen | Rejected and why |
|---|---|---|
| Frontend | React + Vite SPA on Vercel | Next.js: no SSR need; server functions would put uploads behind a 4.5 MB cap |
| Backend host | Render free (Docker) | Hugging Face Spaces: Docker/Gradio Spaces need a paid plan to create |
| OCR | Tesseract (CLI over stdin) | EasyOCR: ~2 GB install, ~1 GB RAM; paid vision APIs: privacy and cost |
| Database | Supabase Postgres (+ Auth) | storing images in Supabase Storage: quota, RLS surface, PII |
| Money | integer minor units, BIGINT | floats/Decimal storage |
| Architecture | modular monolith | microservices: unnecessary operational cost |
