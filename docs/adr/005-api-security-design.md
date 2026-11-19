# ADR 005: API and security design

- Status: Accepted
- Date: 2026-11-17

## Decisions
1. Verify Supabase JWTs locally (JWKS for ES256/RS256; HS256 only if a legacy secret is configured) with issuer,
   audience, `exp`, `sub` required. No network call per request; JWKS outage fails closed with 503.
2. Poll-based OCR with one worker thread, bounded queue, per-user cap, and an in-memory job store with TTL.
   Decoded images are held as grayscale while queued and released immediately after OCR.
3. Body limits in pure-ASGI middleware before multipart parsing; rate limits as dependencies (per user, per IP).
   In-memory limiter is honest about being per-process (single free-tier instance).
4. All write paths go through SQL functions; the API re-validates and recomputes money, the DB re-verifies it.
5. Error envelope with fixed, non-echoing messages; strict integer fields; `extra="forbid"` on requests.
6. One uvicorn worker (512 MB RAM; queue and limiter are in-process).

## Consequences
- A process restart drops in-flight OCR jobs (clients re-upload) and rate-limit counters.
- Scaling out needs a shared limiter/queue (Redis or a platform feature): a production-grade change (see deployment doc).
- Idempotency keys replay the original result without comparing payloads (documented limitation).
