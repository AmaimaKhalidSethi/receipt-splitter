# Database design

PostgreSQL (Supabase). Migrations live in `backend/migrations/` and are applied by
`python -m app.repositories.migrations` (transactional, checksummed, advisory-locked).

```mermaid
erDiagram
  auth_users ||--o{ receipts : owns
  receipts ||--o{ receipt_items : has
  receipts ||--o| split_records : "split once"
  split_records ||--|{ split_participants : has
  auth_users ||--o{ giveaway_boxes : "one per currency"
  giveaway_boxes ||--o{ giveaway_transactions : ledger
  split_records ||--o| giveaway_transactions : deposits
  currencies ||--o{ receipts : prices
```

| Table | Purpose | Key constraints |
|---|---|---|
| `currencies` | Minor-unit exponent per currency, `is_active` switch | exponent 0..4; seed mirrors the Python registry (tested) |
| `receipts` | User-confirmed receipts (never raw OCR, never images) | `total = subtotal + tax + tip - discount`; 1 <= total <= 10^12; `unique(user_id, idempotency_key)`; money columns frozen by trigger |
| `receipt_items` | Line items; duplicates allowed | `unique(receipt_id, position)`; deferred check `subtotal = sum(items)` |
| `split_records` | One equal split per receipt | Euclid: `total = base*n + remainder`, `remainder < n`; policy/giveaway agreement; composite FK keeps owner equal to the receipt's owner |
| `split_participants` | Amount per participant | deferred conservation trigger: `sum(amounts) + giveaway = total` |
| `giveaway_boxes` | Running balance, one per (user, currency) | `balance >= 0` |
| `giveaway_transactions` | Append-only ledger | `amount > 0`; one deposit per split; `balance_after` snapshot |

## Why BIGINT
All money is integer minor units in `BIGINT` (max about 9.22e18). The application caps any amount at
10^12 minor units, so sums of many amounts cannot overflow. `INTEGER` (2.1e9) would overflow at about
21 million PKR.

## Transaction boundaries
`create_receipt()` and `save_split()` are the only write paths. Each is one transaction:
1. advisory lock on `(user, idempotency key)`, so concurrent duplicates serialise;
2. replay check, so the same key returns the original result and never deposits twice;
3. `SELECT ... FOR UPDATE` on the receipt, then the split, participants and the box row, then the ledger entry.
Any failure (including deferred triggers at COMMIT) rolls back everything.

## Row Level Security
RLS is enabled on every public table. Browser roles (`anon`, `authenticated`) have SELECT on their own
rows only and no write privileges or policies; they cannot execute the write functions. FastAPI connects
with a trusted role that bypasses RLS, so **ownership is also enforced in code and in the SQL functions**
(`user_id` is always taken from the verified JWT, never from the request body).

## Supabase connection notes
- Migrations: direct or session-mode connection (port 5432).
- App runtime: transaction-mode pooler (port 6543) with `prepare_threshold=None` (transaction mode has no
  server-side prepared statements) and a small pool (free tier connection limits).
- `migrations/dev/supabase_shim.sql` emulates Supabase roles on plain Postgres for tests. Never run it on Supabase.
