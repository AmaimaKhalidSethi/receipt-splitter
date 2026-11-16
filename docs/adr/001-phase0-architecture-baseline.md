# ADR 001: Architecture baseline (free-tier student deployment)

- Status: Accepted
- Date: 2026-11-16
- Platform facts verified: 2026-11-15 (see "Context")

## Context

Receipt Splitter & Giveaway Box must run at zero cost. Platform facts that constrain the design:

- Vercel Functions reject request/response bodies over 4.5 MB (HTTP 413). Our upload limit is 5 MB.
- Render Free web services: 512 MB RAM, 0.1 CPU, spin down after 15 idle minutes (~1 min wake),
  ephemeral filesystem, may restart at any time, SMTP ports blocked.
- Hugging Face Docker/Gradio Spaces require a paid plan to create (only Static Spaces are free).
- Supabase Free: 500 MB database, 50,000 MAUs, projects pause after 1 week of inactivity, no PITR/backups.
- EasyOCR needs ~2 GB of PyTorch and ~1 GB peak RAM (third-party CPU benchmark): does not fit Render Free.

Sources: vercel.com/docs/functions/limitations, render.com/docs/free,
huggingface.co/docs/hub/en/spaces-overview, supabase.com/docs/pricing.

## Decisions

1. **Frontend:** React + Vite + TypeScript + Tailwind, as a static SPA on Vercel. No SSR, no server
   functions, so uploads can never be routed through Vercel's 4.5 MB body cap.
2. **Uploads go browser -> FastAPI directly** (CORS locked to explicit origins, never `*`).
3. **Backend:** FastAPI modular monolith in Docker on Render (Docker is required to install the Tesseract binary).
4. **OCR:** behind an `OCREngine` interface; Tesseract is the first adapter. EasyOCR and paid vision APIs are rejected for the free tier.
5. **Receipt images are never stored.** They are processed in memory and discarded; only user-confirmed
   structured data is persisted.
6. **OCR flow is poll-based:** `POST /receipts/upload` returns `202 Accepted`, the client polls for the
   result, with concurrency = 1. May be simplified if the Phase 4 Tesseract benchmark on 0.1 CPU is fast enough.
7. **Database/Auth:** Supabase Postgres + Auth. FastAPI performs all writes and re-checks ownership in
   code; RLS stays enabled as defence in depth.
8. **Money:** integer minor units only (no floats). The client never supplies authoritative amounts.

## Alternatives considered

- Next.js: rejected, no SSR need and it adds a server surface that could proxy uploads.
- Hugging Face Spaces: rejected, not free for Docker/Gradio.
- EasyOCR: rejected for the free tier (memory/size).
- Storing images in Supabase Storage: rejected (quota, RLS surface, PII retention).

## Consequences

- A cold start of up to ~1 min is expected; the UI needs a "waking server" state.
- Supabase may pause and has no backups: this is a student deployment, not production-grade.
- Tesseract timing on 0.1 CPU is unmeasured (assumption to test in Phase 4).
