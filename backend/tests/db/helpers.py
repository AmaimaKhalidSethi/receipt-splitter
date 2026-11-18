"""Helpers that drive the DB functions with amounts computed by the Python financial engine."""

import uuid

import psycopg

from app.services.financial_engine import get_policy, split_equally


def new_user(conn: psycopg.Connection) -> uuid.UUID:
    uid = uuid.uuid4()
    conn.execute("insert into auth.users (id, email) values (%s, %s)", (uid, f"{uid}@example.test"))
    conn.commit()
    return uid


def make_receipt(
    conn: psycopg.Connection,
    user: uuid.UUID,
    total: int = 100400,
    currency: str = "PKR",
    key: uuid.UUID | None = None,
) -> uuid.UUID:
    row = conn.execute(
        "select receipt_id, replayed from public.create_receipt("
        "%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            user,
            key or uuid.uuid4(),
            "Test Cafe",
            None,
            currency,
            total,
            0,
            0,
            0,
            total,
            ["Item"],
            [1],
            [total],
        ),
    ).fetchone()
    conn.commit()
    assert row is not None
    return row[0]  # type: ignore[no-any-return]


def save_split(
    conn: psycopg.Connection,
    user: uuid.UUID,
    receipt: uuid.UUID,
    n: int = 3,
    policy: str = "giveaway_box",
    key: uuid.UUID | None = None,
    total: int = 100400,
) -> tuple[uuid.UUID, bool]:
    r = split_equally(total, n, get_policy(policy))
    row = conn.execute(
        "select split_id, replayed from public.save_split(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            user,
            receipt,
            key or uuid.uuid4(),
            policy,
            r.base_share_minor,
            r.remainder_minor,
            r.giveaway_minor,
            [f"P{i + 1}" for i in range(n)],
            list(r.shares_minor),
        ),
    ).fetchone()
    conn.commit()
    assert row is not None
    return row[0], row[1]


def box_balance(conn: psycopg.Connection, user: uuid.UUID, currency: str = "PKR") -> int:
    row = conn.execute(
        "select balance_minor from public.giveaway_boxes where user_id=%s and currency_code=%s",
        (user, currency),
    ).fetchone()
    conn.rollback()
    return 0 if row is None else int(row[0])


def ledger_sum(conn: psycopg.Connection, user: uuid.UUID) -> int:
    row = conn.execute(
        "select coalesce(sum(amount_minor),0) from public.giveaway_transactions where user_id=%s",
        (user,),
    ).fetchone()
    conn.rollback()
    assert row is not None
    return int(row[0])
