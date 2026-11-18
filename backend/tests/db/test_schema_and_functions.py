import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg import errors

from app.repositories.migrations import MIGRATIONS_DIR, MigrationError, apply_migrations
from app.services.financial_engine import DEFAULT_REGISTRY

from .helpers import box_balance, ledger_sum, make_receipt, new_user, save_split


def test_migrations_are_idempotent_and_checksummed(db_url: str, tmp_path: Path) -> None:
    with psycopg.connect(db_url, autocommit=True) as c:
        assert apply_migrations(c) == []  # already applied by the fixture
        # editing an applied migration must be detected
        copy = tmp_path / "m"
        copy.mkdir()
        for f in MIGRATIONS_DIR.glob("*.sql"):
            (copy / f.name).write_text(f.read_text())
        (copy / "0001_init.sql").write_text("-- tampered\n" + (copy / "0001_init.sql").read_text())
        with pytest.raises(MigrationError, match="modified after being applied"):
            apply_migrations(c, copy)


def test_failed_migration_leaves_no_trace(db_url: str, tmp_path: Path) -> None:
    d = tmp_path / "m"
    d.mkdir()
    (d / "0099_broken.sql").write_text("create table public.half_done (id int); select 1/0;")
    with psycopg.connect(db_url, autocommit=True) as c:
        with pytest.raises(errors.DivisionByZero):
            apply_migrations(c, d)
        assert c.execute("select to_regclass('public.half_done')").fetchone() == (None,)
        assert c.execute(
            "select count(*) from public.schema_migrations where version='0099_broken.sql'"
        ).fetchone() == (0,)


def test_currency_seed_matches_python_registry(conn: psycopg.Connection) -> None:
    rows = {
        r[0]: (r[1], r[2])
        for r in conn.execute("select code, minor_unit_exponent, is_active from public.currencies")
    }
    expected = {
        c.code: (c.exponent, c.code in DEFAULT_REGISTRY.active_codes)
        for c in DEFAULT_REGISTRY.known.values()
    }
    assert rows == expected


def test_save_split_default_policy_deposits_remainder(conn: psycopg.Connection) -> None:
    u = new_user(conn)
    r = make_receipt(conn, u)
    split_id, replayed = save_split(conn, u, r, n=3)
    assert replayed is False
    assert box_balance(conn, u) == 2 == ledger_sum(conn, u)
    amounts = [
        x[0]
        for x in conn.execute(
            "select amount_minor from public.split_participants where split_id=%s order by position",
            (split_id,),
        )
    ]
    assert amounts == [33466, 33466, 33466]


def test_round_robin_policy_leaves_box_empty(conn: psycopg.Connection) -> None:
    u = new_user(conn)
    r = make_receipt(conn, u)
    split_id, _ = save_split(conn, u, r, n=3, policy="round_robin")
    amounts = [
        x[0]
        for x in conn.execute(
            "select amount_minor from public.split_participants where split_id=%s order by position",
            (split_id,),
        )
    ]
    assert amounts == [33467, 33467, 33466] and sum(amounts) == 100400
    assert box_balance(conn, u) == 0
    assert conn.execute(
        "select count(*) from public.giveaway_transactions where user_id=%s", (u,)
    ).fetchone() == (0,)


def test_ledger_balance_always_equals_sum_of_transactions(conn: psycopg.Connection) -> None:
    u = new_user(conn)
    for total in (100400, 1001, 7, 999):
        save_split(conn, u, make_receipt(conn, u, total=total), n=3, total=total)
    assert box_balance(conn, u) == ledger_sum(conn, u)
    last = conn.execute(
        "select balance_after_minor from public.giveaway_transactions where user_id=%s order by created_at desc, id desc limit 1",
        (u,),
    ).fetchone()
    assert last is not None and last[0] == box_balance(conn, u)


def test_idempotent_replay_does_not_double_deposit(conn: psycopg.Connection) -> None:
    u = new_user(conn)
    r = make_receipt(conn, u)
    key = uuid.uuid4()
    first, replay1 = save_split(conn, u, r, key=key)
    second, replay2 = save_split(conn, u, r, key=key)
    assert (replay1, replay2) == (False, True) and first == second
    assert box_balance(conn, u) == 2


def test_create_receipt_is_idempotent(conn: psycopg.Connection) -> None:
    u = new_user(conn)
    key = uuid.uuid4()
    a, b = make_receipt(conn, u, key=key), make_receipt(conn, u, key=key)
    assert a == b
    assert conn.execute(
        "select count(*) from public.receipts where user_id=%s", (u,)
    ).fetchone() == (1,)


def test_receipt_can_only_be_split_once_with_a_new_key(conn: psycopg.Connection) -> None:
    u = new_user(conn)
    r = make_receipt(conn, u)
    save_split(conn, u, r)
    with pytest.raises(errors.UniqueViolation) as exc:
        save_split(conn, u, r)
    assert exc.value.diag.constraint_name == "split_one_per_receipt"
    conn.rollback()
    assert box_balance(conn, u) == 2  # the failed attempt rolled back completely


def test_cannot_split_another_users_receipt(conn: psycopg.Connection) -> None:
    alice, mallory = new_user(conn), new_user(conn)
    r = make_receipt(conn, alice)
    with pytest.raises(errors.NoDataFound):  # 'receipt_not_found' (P0002), same as a missing id
        save_split(conn, mallory, r)
    conn.rollback()
    assert box_balance(conn, mallory) == 0


@pytest.mark.parametrize(
    ("sql", "constraint"),
    [
        (
            "insert into public.receipts (user_id,currency_code,subtotal_minor,total_minor) values (%(u)s,'PKR',100,99)",
            "receipts_total_formula",
        ),
        (
            "insert into public.receipts (user_id,currency_code,subtotal_minor,total_minor) values (%(u)s,'PKR',-1,-1)",
            None,
        ),
        (
            "insert into public.receipts (user_id,currency_code,subtotal_minor,total_minor) values (%(u)s,'PKR',0,0)",
            None,
        ),
        (
            "insert into public.receipts (user_id,currency_code,subtotal_minor,total_minor) values (%(u)s,'PKR',1000000000001,1000000000001)",
            None,
        ),
        (
            "insert into public.receipts (user_id,currency_code,subtotal_minor,total_minor) values (%(u)s,'XXX',100,100)",
            None,
        ),
    ],
)
def test_receipt_check_constraints(
    conn: psycopg.Connection, sql: str, constraint: str | None
) -> None:
    u = new_user(conn)
    with pytest.raises((errors.CheckViolation, errors.ForeignKeyViolation)) as exc:
        conn.execute(sql, {"u": u})
    if constraint:
        assert exc.value.diag.constraint_name == constraint


def test_db_rejects_remainder_not_less_than_participants(conn: psycopg.Connection) -> None:
    u = new_user(conn)
    r = make_receipt(conn, u)
    with pytest.raises(
        errors.CheckViolation
    ):  # 100400 = 33466*3 + 2 is right; claim 100400 = 33465*3 + 5
        conn.execute(
            "select * from public.save_split(%s,%s,%s,'giveaway_box',33465,5,5,%s,%s)",
            (u, r, uuid.uuid4(), ["a", "b", "c"], [33465] * 3),
        )


def test_db_rejects_wrong_policy_giveaway_amount(conn: psycopg.Connection) -> None:
    u = new_user(conn)
    r = make_receipt(conn, u)
    with pytest.raises(errors.CheckViolation):  # giveaway_box must deposit exactly the remainder
        conn.execute(
            "select * from public.save_split(%s,%s,%s,'giveaway_box',33466,2,0,%s,%s)",
            (u, r, uuid.uuid4(), ["a", "b", "c"], [33466] * 3),
        )


def test_conservation_trigger_rejects_participants_that_lose_money(
    conn: psycopg.Connection,
) -> None:
    u = new_user(conn)
    r = make_receipt(conn, u)
    # Arithmetic on the split row is fine, but participant amounts sum to 1 less than they should.
    with pytest.raises(errors.CheckViolation, match="conservation"):
        conn.execute(
            "select * from public.save_split(%s,%s,%s,'giveaway_box',33466,2,2,%s,%s)",
            (u, r, uuid.uuid4(), ["a", "b", "c"], [33466, 33466, 33465]),
        )
        conn.commit()  # deferred trigger fires at COMMIT
    conn.rollback()
    assert box_balance(conn, u) == 0


def test_receipt_subtotal_must_equal_sum_of_items(conn: psycopg.Connection) -> None:
    u = new_user(conn)
    with pytest.raises(errors.CheckViolation, match="subtotal"):
        conn.execute(
            "select * from public.create_receipt(%s,%s,'x',null,'PKR',1000,0,0,0,1000,%s,%s,%s)",
            (u, uuid.uuid4(), ["a", "b"], [1, 1], [400, 500]),
        )
        conn.commit()
    conn.rollback()


def test_financial_records_are_append_only(conn: psycopg.Connection) -> None:
    u = new_user(conn)
    r = make_receipt(conn, u)
    split_id, _ = save_split(conn, u, r)
    for sql in (
        "update public.split_records set giveaway_minor = 0 where id = %s",
        "update public.split_participants set amount_minor = 0 where split_id = %s",
        "update public.giveaway_transactions set amount_minor = 1 where split_id = %s",
    ):
        with pytest.raises(errors.CheckViolation, match="append-only"):
            conn.execute(sql, (split_id,))
        conn.rollback()
    with pytest.raises(errors.CheckViolation, match="immutable"):
        # keeps total = subtotal + tax + tip - discount valid, so only the guard trigger can stop it
        conn.execute(
            "update public.receipts set tax_minor = 5, total_minor = total_minor + 5 where id=%s",
            (r,),
        )
    conn.rollback()
    conn.execute(
        "update public.receipts set deleted_at = now() where id=%s", (r,)
    )  # soft delete is allowed
    conn.commit()


def test_deleting_a_user_cascades_everything(conn: psycopg.Connection) -> None:
    u = new_user(conn)
    save_split(conn, u, make_receipt(conn, u))
    conn.execute("delete from auth.users where id=%s", (u,))
    conn.commit()
    for table in ("receipts", "split_records", "giveaway_boxes", "giveaway_transactions"):
        assert conn.execute(
            f"select count(*) from public.{table} where user_id=%s", (u,)
        ).fetchone() == (0,)  # noqa: S608
