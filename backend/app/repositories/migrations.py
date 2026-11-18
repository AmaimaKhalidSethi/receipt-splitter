"""Tiny, safe SQL migration runner (psycopg 3).

* Applies migrations/NNNN_name.sql in order, each inside ONE transaction together with its
  bookkeeping row, so a failure leaves the database exactly as it was (no half-applied schema).
* Records a SHA-256 checksum; editing an already-applied migration is detected and refused.
* A Postgres advisory lock prevents two runners from migrating at once.
* Run it over a DIRECT or SESSION-mode connection (port 5432), not the transaction pooler.

    python -m app.repositories.migrations --database-url "$DATABASE_URL" [--dev-shim]
"""

import argparse
import hashlib
import re
from pathlib import Path

import psycopg

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"
_LOCK_KEY = 727_274
_NAME_RE = re.compile(r"\d{4}_[a-z0-9_]+\.sql")


_LOCKDOWN_SQL = """
alter table public.schema_migrations enable row level security;
do $$ begin
  if exists (select from pg_roles where rolname = 'anon') then
    revoke all on public.schema_migrations from anon;
  end if;
  if exists (select from pg_roles where rolname = 'authenticated') then
    revoke all on public.schema_migrations from authenticated;
  end if;
end $$;
"""


class MigrationError(Exception):
    pass


def _checksum(sql: str) -> str:
    return hashlib.sha256(sql.encode()).hexdigest()


def apply_dev_shim(conn: psycopg.Connection, directory: Path = MIGRATIONS_DIR) -> None:
    """Emulate Supabase auth schema/roles on plain Postgres. NEVER use on real Supabase."""
    conn.execute((directory / "dev" / "supabase_shim.sql").read_text())


def apply_migrations(conn: psycopg.Connection, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Apply pending migrations; return the names that ran. `conn` must be in autocommit mode."""
    if not conn.autocommit:
        raise MigrationError("migration connection must use autocommit=True")
    conn.execute("select pg_advisory_lock(%s)", (_LOCK_KEY,))
    try:
        conn.execute(
            "create table if not exists public.schema_migrations ("
            "version text primary key, checksum text not null, "
            "applied_at timestamptz not null default now())"
        )
        conn.execute(_LOCKDOWN_SQL)
        rows = conn.execute("select version, checksum from public.schema_migrations").fetchall()
        applied: dict[str, str] = {str(version): str(checksum) for version, checksum in rows}
        ran: list[str] = []
        for path in sorted(directory.glob("*.sql")):
            if not _NAME_RE.fullmatch(path.name):
                raise MigrationError(f"bad migration file name: {path.name}")
            sql = path.read_text()
            digest = _checksum(sql)
            if path.name in applied:
                if applied[path.name] != digest:
                    raise MigrationError(f"{path.name} was modified after being applied")
                continue
            with conn.transaction():
                conn.execute(sql)
                conn.execute(
                    "insert into public.schema_migrations (version, checksum) values (%s, %s)",
                    (path.name, digest),
                )
            ran.append(path.name)
        return ran
    finally:
        conn.execute("select pg_advisory_unlock(%s)", (_LOCK_KEY,))


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--dev-shim", action="store_true", help="local Postgres only")
    args = parser.parse_args()
    with psycopg.connect(args.database_url, autocommit=True) as conn:
        if args.dev_shim:
            apply_dev_shim(conn)
        ran = apply_migrations(conn)
    print("applied:", ", ".join(ran) if ran else "nothing (already up to date)")


if __name__ == "__main__":
    main()
