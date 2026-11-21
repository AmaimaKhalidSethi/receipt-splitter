# Platform research (Phase 0)

Verified **2026-11-15** from primary documentation where possible. "Unverified" items are called out explicitly.
Re-check before relying on any limit: free tiers change.

| Fact | Source | Status |
|---|---|---|
| Vercel Functions reject request/response bodies over 4.5 MB (413) | https://vercel.com/docs/functions/limitations | verified (text read via a Vercel-hosted mirror) |
| Render Free web service: 512 MB RAM, 0.1 CPU, sleeps after 15 idle min (~1 min wake), ephemeral disk, may restart any time, SMTP ports blocked | https://render.com/docs/free | verified |
| Render Blueprint fields (`runtime: docker`, `dockerfilePath`, `dockerContext`, `healthCheckPath`, `sync: false`) | https://render.com/docs/blueprint-spec | verified |
| Hugging Face: Docker/Gradio Spaces need a paid plan to create; only Static Spaces are free for everyone | https://huggingface.co/docs/hub/en/spaces-overview | verified. Older tutorials still describe free CPU Basic Spaces |
| Supabase Free: 500 MB DB, 1 GB storage, 5 GB egress, 50,000 MAUs, 2 active projects; pauses after 1 week inactivity; no PITR | https://supabase.com/docs/pricing | verified via pricing page and 2026 guides; pause timing not re-tested |
| Supabase JWTs verified via the project's JWKS (ES256/RS256), legacy HS256 secret supported | https://supabase.com/docs/guides/auth/jwts | verified |
| Transaction-mode pooler has no server-side prepared statements (use `prepare_threshold=None`) | https://supabase.com/kb/troubleshooting/disabling-prepared-statements-qL8lEL | verified |
| EasyOCR: about 2 GB PyTorch install, ~1 GB peak RAM on CPU (single third-party benchmark), ~94 MiB weights downloaded on first use | third-party review | **weak evidence**: one benchmark, one environment |
| Google Cloud Vision: first 1,000 units/month free, then about $1.50 per 1,000 for text detection | https://cloud.google.com/vision/pricing | verified; whether a billing account is required for the free quota is **unverified** |
| Whether API traffic resets Supabase's inactivity timer | n/a | **unverified**: test after deploying (docs/DEPLOYMENT.md) |
| Tesseract timing on Render's 0.1 CPU | n/a | **unverified**: measure with `smoke_test.py` after deploying. Sandbox (1 vCPU): 0.4 s clean, 2.1 s worst case (synthetic) |

## Free vs trial vs usage-based
Genuinely free (within limits): Vercel Hobby (non-commercial terms, not re-verified), Render Free, Supabase Free, Tesseract, GitHub Actions
on public repositories. Usage-based with a free quota that can later incur charges: Google Cloud Vision. Not free: Hugging Face Docker Spaces.

## Comparison matrix
| Option | Cost | Limitation | Operational complexity | Verdict |
|---|---|---|---|---|
| Vercel Hobby (static SPA) | $0 | 4.5 MB function body cap (avoided) | low | use |
| Render Free (Docker) | $0 | 0.1 CPU, 512 MB, sleep, ephemeral disk | medium | use, with caveats |
| HF Spaces (Docker) | paid | not zero-cost | n/a | reject |
| Supabase Free | $0 | pause, no backups, 500 MB | low | use |
| Tesseract | $0 | weaker on faded/skewed prints; needs preprocessing | low | use |
| EasyOCR | $0 | ~2 GB install, ~1 GB RAM | high | reject on free tier |
| Google Vision | free quota then usage | receipts leave your infrastructure; vendor dependency | low | optional adapter later |
