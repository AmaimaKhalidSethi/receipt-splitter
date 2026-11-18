import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import psycopg
import pytest
from psycopg import errors

from .helpers import box_balance, ledger_sum, make_receipt, new_user, save_split

OWNED = ("receipts", "split_records", "giveaway_boxes", "giveaway_transactions")
ALL_TABLES = (*OWNED, "receipt_items", "split_participants")


def act_as(conn: psycopg.Connection, role: str, user: uuid.UUID | None = None) -> None:
    """Drop to a Supabase-like role for the rest of the transaction (rolled back by the test)."""
    conn.execute(f"set local role {role}")  # noqa: S608 - role is a test constant
    if user:
        conn.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(user),))


def seed(conn: psycopg.Connection) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    alice, bob = new_user(conn), new_user(conn)
    receipt = make_receipt(conn, alice)
    save_split(conn, alice, receipt)
    save_split(conn, bob, make_receipt(conn, bob, total=500), n=3, total=500)
    return alice, bob, receipt


def test_every_public_table_has_rls_enabled(conn: psycopg.Connection) -> None:
    rows = conn.execute(
        "select c.relname, c.relrowsecurity from pg_class c join pg_namespace n on n.oid=c.relnamespace "
        "where n.nspname='public' and c.relkind='r'"
    ).fetchall()
    assert rows
    assert [name for name, rls in rows if not rls] == []


def test_users_only_see_their_own_rows(conn: psycopg.Connection) -> None:
    alice, bob, _ = seed(conn)
    for table in OWNED:
        act_as(conn, "authenticated", alice)
        mine = conn.execute(f"select count(*) from public.{table}").fetchone()  # noqa: S608
        theirs = conn.execute(
            f"select count(*) from public.{table} where user_id=%s", (bob,)
        ).fetchone()  # noqa: S608
        conn.rollback()
        assert mine is not None and mine[0] >= 1
        assert theirs == (0,)


def test_child_tables_do_not_leak_across_users(conn: psycopg.Connection) -> None:
    _, bob, _ = seed(conn)
    act_as(conn, "authenticated", bob)
    bob_items = conn.execute("select count(*) from public.receipt_items").fetchone()
    bob_parts = conn.execute("select count(*) from public.split_participants").fetchone()
    conn.rollback()
    assert bob_items == (1,) and bob_parts == (3,)  # only Bob's own, never Alice's


def test_no_identity_means_no_rows(conn: psycopg.Connection) -> None:
    seed(conn)
    act_as(conn, "authenticated")  # authenticated role but no sub claim: auth.uid() is NULL
    assert conn.execute("select count(*) from public.receipts").fetchone() == (0,)
    conn.rollback()


@pytest.mark.parametrize(
    "sql",
    [
        "insert into public.receipts (user_id,currency_code,subtotal_minor,total_minor) values (gen_random_uuid(),'PKR',1,1)",
        "update public.giveaway_boxes set balance_minor = 999999",
        "delete from public.giveaway_transactions",
        "delete from public.receipts",
        "update public.split_records set giveaway_minor = 0",
        "truncate public.giveaway_boxes",
    ],
)
def test_browser_roles_cannot_write_financial_tables(conn: psycopg.Connection, sql: str) -> None:
    alice, _, _ = seed(conn)
    act_as(conn, "authenticated", alice)
    with pytest.raises(errors.InsufficientPrivilege):
        conn.execute(sql)
    conn.rollback()


def test_anon_cannot_read_user_data_but_can_read_currencies(conn: psycopg.Connection) -> None:
    seed(conn)
    act_as(conn, "anon")
    assert conn.execute("select count(*) from public.currencies").fetchone() == (5,)
    conn.rollback()
    for table in ALL_TABLES:
        act_as(conn, "anon")
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute(f"select * from public.{table}")  # noqa: S608
        conn.rollback()


def test_browser_roles_cannot_call_write_functions(conn: psycopg.Connection) -> None:
    alice, _, receipt = seed(conn)
    for role in ("authenticated", "anon"):
        act_as(conn, role, alice)
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute(
                "select * from public.save_split(%s,%s,%s,'giveaway_box',1,0,0,%s,%s)",
                (alice, receipt, uuid.uuid4(), ["a"], [1]),
            )
        conn.rollback()


def test_service_role_can_call_write_functions(conn: psycopg.Connection) -> None:
    u = new_user(conn)
    act_as(conn, "service_role")
    row = conn.execute(
        "select receipt_id from public.create_receipt(%s,%s,null,null,'PKR',10,0,0,0,10,%s,%s,%s)",
        (u, uuid.uuid4(), ["x"], [1], [10]),
    ).fetchone()
    assert row is not None
    conn.rollback()


def test_soft_deleted_receipts_are_hidden_by_rls(conn: psycopg.Connection) -> None:
    alice, _, receipt = seed(conn)
    conn.execute("update public.receipts set deleted_at = now() where id=%s", (receipt,))
    conn.commit()
    act_as(conn, "authenticated", alice)
    assert conn.execute(
        "select count(*) from public.receipts where id=%s", (receipt,)
    ).fetchone() == (0,)
    conn.rollback()
    assert box_balance(conn, alice) == 2  # the ledger is untouched by deleting the receipt


# ---- Concurrency: each worker has its own connection/transaction --------------------------


def _run(
    db_url: str, fn: Callable[..., Any], n: int, per_worker: list[tuple[Any, ...]] | None = None
) -> list[Any]:
    def worker(args: tuple[Any, ...]) -> Any:
        try:
            with psycopg.connect(db_url) as c:
                return fn(c, *args)
        except Exception as e:  # noqa: BLE001 - collected and asserted on by the caller
            return e

    arg_list = per_worker or [()] * n
    with ThreadPoolExecutor(max_workers=len(arg_list)) as pool:
        return list(pool.map(worker, arg_list))


def test_concurrent_deposits_never_lose_money(db_url: str, conn: psycopg.Connection) -> None:
    u = new_user(conn)
    receipts = [make_receipt(conn, u) for _ in range(12)]  # each deposits remainder 2
    results = _run(db_url, lambda c, r: save_split(c, u, r), 12, [(r,) for r in receipts])
    assert all(isinstance(x, tuple) for x in results), results
    assert box_balance(conn, u) == 24 == ledger_sum(conn, u)
    seen = {
        x[0]
        for x in conn.execute(
            "select balance_after_minor from public.giveaway_transactions where user_id=%s", (u,)
        )
    }
    conn.rollback()
    assert seen == set(range(2, 26, 2))  # a strictly increasing running balance, no lost update


def test_same_idempotency_key_concurrently_creates_exactly_one_split(
    db_url: str, conn: psycopg.Connection
) -> None:
    u = new_user(conn)
    r = make_receipt(conn, u)
    key = uuid.uuid4()
    results = _run(db_url, lambda c: save_split(c, u, r, key=key), 10)
    assert all(isinstance(x, tuple) for x in results), results
    assert sorted(x[1] for x in results) == [False] + [True] * 9
    assert len({x[0] for x in results}) == 1
    assert box_balance(conn, u) == 2


def test_same_receipt_with_different_keys_concurrently_succeeds_once(
    db_url: str, conn: psycopg.Connection
) -> None:
    u = new_user(conn)
    r = make_receipt(conn, u)
    results = _run(db_url, lambda c: save_split(c, u, r), 8)
    ok = [x for x in results if isinstance(x, tuple)]
    failed = [x for x in results if isinstance(x, errors.UniqueViolation)]
    assert len(ok) == 1 and len(failed) == 7, results
    assert {f.diag.constraint_name for f in failed} == {"split_one_per_receipt"}
    assert box_balance(conn, u) == 2 == ledger_sum(conn, u)


def test_duplicate_create_receipt_requests_make_one_receipt(
    db_url: str, conn: psycopg.Connection
) -> None:
    u = new_user(conn)
    key = uuid.uuid4()
    results = _run(db_url, lambda c: make_receipt(c, u, key=key), 8)
    assert all(isinstance(x, uuid.UUID) for x in results), results
    assert len(set(results)) == 1
    assert conn.execute(
        "select count(*) from public.receipts where user_id=%s", (u,)
    ).fetchone() == (1,)
