# ADR 003: Database as the last line of defence

- Status: Accepted
- Date: 2026-11-16

## Decision
1. Business writes go through two SQL functions (`create_receipt`, `save_split`) executed in single
   transactions, called only by the backend role. Browsers never write financial tables.
2. The database re-verifies the money invariants (CHECK constraints plus deferred constraint triggers), so a
   bug or a bypass in the application layer cannot persist an inconsistent record.
3. Splits, participants and the ledger are append-only; receipts are soft-deleted (the ledger survives).
4. Idempotency keys plus advisory locks make retries and double-clicks safe.
5. Plain SQL migrations with a small custom runner (checksums, transactional, advisory lock) instead of an ORM
   migration tool: fewer dependencies, SQL is the portfolio artefact, and Supabase can run it directly.
6. psycopg 3 with `prepare_threshold=None` for the transaction pooler.

## Alternatives considered
- SQLAlchemy/Alembic: heavier, hides the constraints we want to showcase.
- Supabase client (PostgREST) writes from the browser: would put authoritative amounts in client hands.
- Application-level balance updates (read-modify-write): lost updates under concurrency; rejected for row-locked SQL.

## Consequences
- Constraint and function behaviour is tested against a real PostgreSQL 16 (CI uses a service container).
- Deleting a user cascades all of their data (needed for erasure); app roles have no DELETE grant.
