# From free student deployment to genuinely production-grade

Well-written code does not make an infrastructure arrangement production-grade. This project is a **student deployment**.
What would have to change:

| Concern | Free student deployment | Production-grade |
|---|---|---|
| Availability | Render free sleeps after 15 min; ~1 min cold start; may restart any time; single instance; no SLA | Always-on paid instances (2+), health-checked, zero-downtime deploys, SLA |
| Database durability | Supabase Free: no backups/PITR, projects pause after inactivity | Paid plan with daily backups + point-in-time recovery, tested restores, no pausing, read replicas if needed |
| OCR capacity | 0.1 CPU, in-process queue (lost on restart), 1 worker | Dedicated worker service + durable queue (Redis/SQS), autoscaling, or a managed vision API behind `OCREngine` |
| Rate limiting | in-memory, per process | shared store (Redis) or edge/WAF limits, per-IP and per-user, abuse monitoring |
| Idempotency, ledger | already DB-enforced (portable) | unchanged, add reconciliation job comparing balances to ledger sums |
| Observability | stdout logs | structured logs shipped to a store, metrics, tracing, alerting, error tracking, uptime checks |
| Security | tested controls, no WAF | WAF/CDN, secret manager, dependency/SAST/DAST scanning in CI, audit logs, pentest, incident runbook |
| Privacy/compliance | images never stored | data-retention policy, privacy notice, account/data deletion flow tested, region choice, DPA with vendors |
| Migrations | manual, forward-only, run from a laptop | CI/CD job with approvals, pre-deploy hook, expand/contract strategy, rollback plan |
| Networking | public URLs | custom domains, private networking to the DB, IP allow-listing, TLS config review |
| Testing | unit/integration/property; no load or E2E in real browsers | load tests, Playwright E2E, chaos/failure drills, staging environment mirroring production |
| Cost | $0, with hard limits | budget alerts, capacity planning |

If a vision API replaces Tesseract: receipts leave your infrastructure, so privacy terms, retention and cost per call matter
(see the Phase 0 matrix). Keep it behind the `OCREngine` interface so Tesseract remains the offline fallback.
