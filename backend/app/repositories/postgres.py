"""PostgreSQL repository (psycopg 3). The only layer that talks to the database.

Every query is parameterised (no string-built SQL) and scoped by user_id taken from the verified
JWT, so a guessed id from another user simply finds nothing (broken-object-level-auth defence).
Writes go through the SQL functions create_receipt()/save_split() (one transaction each).
Connection notes: the app uses the transaction-mode pooler, so prepared statements are disabled.
"""

import base64
import binascii
import logging
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date, datetime
from typing import Any

import psycopg
from psycopg import errors
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

from app.core.errors import AppError

log = logging.getLogger("app.repository")
Row = dict[str, Any]


def make_pool(database_url: str, max_size: int) -> ConnectionPool[psycopg.Connection[Row]]:
    return ConnectionPool(
        database_url,
        min_size=1,
        max_size=max_size,
        timeout=5,  # fail fast (503) instead of queueing forever when the pool is exhausted
        kwargs={"row_factory": dict_row, "prepare_threshold": None, "connect_timeout": 10},
        check=ConnectionPool.check_connection,  # drop connections the server closed while idle
        open=False,
    )


def encode_cursor(created_at: datetime, row_id: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(f"{created_at.isoformat()}|{row_id}".encode()).decode()


def decode_cursor(cursor: str | None) -> tuple[datetime, uuid.UUID] | None:
    if cursor is None:
        return None
    try:
        ts, rid = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        return datetime.fromisoformat(ts), uuid.UUID(rid)
    except (ValueError, binascii.Error, UnicodeDecodeError):
        raise AppError(422, "invalid_cursor", "Invalid pagination cursor.") from None


@contextmanager
def translate_db_errors() -> Iterator[None]:
    """Map database failures to safe API errors; never leak SQL or constraint text to clients."""
    try:
        yield
    except errors.NoDataFound:
        raise AppError(404, "receipt_not_found", "Receipt not found.") from None
    except errors.UniqueViolation as exc:
        name = exc.diag.constraint_name or ""
        if name == "split_one_per_receipt":
            raise AppError(409, "already_split", "This receipt has already been split.") from None
        raise AppError(409, "conflict", "The request conflicts with existing data.") from None
    except (errors.CheckViolation, errors.ForeignKeyViolation, errors.InvalidParameterValue) as exc:
        log.error("database rejected financial data: %s", exc.diag.constraint_name)
        raise AppError(
            422, "invalid_financial_data", "The data was rejected as inconsistent."
        ) from None
    except (PoolTimeout, psycopg.OperationalError):
        log.exception("database unavailable")
        raise AppError(503, "db_unavailable", "The database is temporarily unavailable.") from None


class Repository:
    def __init__(self, pool: ConnectionPool[psycopg.Connection[Row]]) -> None:
        self._pool = pool

    def ping(self) -> None:
        """Cheapest possible round trip: proves the pool, the network and the database are alive."""
        with translate_db_errors(), self._pool.connection() as conn:
            conn.execute("select 1")

    # ------------------------------------------------------------------ receipts
    def create_receipt(
        self,
        user_id: uuid.UUID,
        key: uuid.UUID,
        *,
        currency: str,
        merchant: str | None,
        receipt_date: date | None,
        subtotal: int,
        tax: int,
        discount: int,
        tip: int,
        total: int,
        items: Sequence[tuple[str, int, int]],
    ) -> tuple[uuid.UUID, bool]:
        with translate_db_errors(), self._pool.connection() as conn:
            row = conn.execute(
                "select receipt_id, replayed from public.create_receipt("
                "%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::text[],%s::int[],%s::bigint[])",
                (
                    user_id,
                    key,
                    merchant,
                    receipt_date,
                    currency,
                    subtotal,
                    tax,
                    discount,
                    tip,
                    total,
                    [i[0] for i in items],
                    [i[1] for i in items],
                    [i[2] for i in items],
                ),
            ).fetchone()
        if row is None:  # a SQL function that always returns a row did not
            raise RuntimeError("database function returned no row")
        return row["receipt_id"], row["replayed"]

    def get_receipt(self, user_id: uuid.UUID, receipt_id: uuid.UUID) -> Row | None:
        with translate_db_errors(), self._pool.connection() as conn:
            receipt = conn.execute(
                "select * from public.receipts where id=%s and user_id=%s and deleted_at is null",
                (receipt_id, user_id),
            ).fetchone()
            if receipt is None:
                return None
            receipt["items"] = conn.execute(
                "select position, name, quantity, line_total_minor from public.receipt_items "
                "where receipt_id=%s order by position",
                (receipt_id,),
            ).fetchall()
            split = conn.execute(
                "select * from public.split_records where receipt_id=%s and user_id=%s",
                (receipt_id, user_id),
            ).fetchone()
            if split is not None:
                split["participants"] = conn.execute(
                    "select position, name, amount_minor from public.split_participants "
                    "where split_id=%s order by position",
                    (split["id"],),
                ).fetchall()
            receipt["split"] = split
            return receipt

    def list_receipts(
        self, user_id: uuid.UUID, limit: int, cursor: tuple[datetime, uuid.UUID] | None
    ) -> tuple[list[Row], str | None]:
        sql = (
            "select r.id, r.merchant, r.receipt_date, r.currency_code, r.total_minor, r.created_at, "
            "exists (select 1 from public.split_records s where s.receipt_id = r.id) as has_split "
            "from public.receipts r where r.user_id=%s and r.deleted_at is null"
        )
        params: list[Any] = [user_id]
        if cursor:
            sql += " and (r.created_at, r.id) < (%s, %s)"
            params += list(cursor)
        sql += " order by r.created_at desc, r.id desc limit %s"
        params.append(limit + 1)
        with translate_db_errors(), self._pool.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        next_cursor = (
            encode_cursor(rows[limit - 1]["created_at"], rows[limit - 1]["id"])
            if len(rows) > limit
            else None
        )
        return rows[:limit], next_cursor

    def soft_delete_receipt(self, user_id: uuid.UUID, receipt_id: uuid.UUID) -> bool:
        with translate_db_errors(), self._pool.connection() as conn:
            cur = conn.execute(
                "update public.receipts set deleted_at = now() "
                "where id=%s and user_id=%s and deleted_at is null",
                (receipt_id, user_id),
            )
            return cur.rowcount == 1

    # ------------------------------------------------------------------ splits
    def save_split(
        self,
        user_id: uuid.UUID,
        receipt_id: uuid.UUID,
        key: uuid.UUID,
        *,
        policy: str,
        base_share: int,
        remainder: int,
        giveaway: int,
        names: Sequence[str],
        amounts: Sequence[int],
    ) -> tuple[uuid.UUID, bool]:
        with translate_db_errors(), self._pool.connection() as conn:
            row = conn.execute(
                "select split_id, replayed from public.save_split(%s,%s,%s,%s,%s,%s,%s,%s::text[],%s::bigint[])",
                (
                    user_id,
                    receipt_id,
                    key,
                    policy,
                    base_share,
                    remainder,
                    giveaway,
                    list(names),
                    list(amounts),
                ),
            ).fetchone()
        if row is None:  # a SQL function that always returns a row did not
            raise RuntimeError("database function returned no row")
        return row["split_id"], row["replayed"]

    def get_split(self, user_id: uuid.UUID, split_id: uuid.UUID) -> Row | None:
        with translate_db_errors(), self._pool.connection() as conn:
            split = conn.execute(
                "select * from public.split_records where id=%s and user_id=%s", (split_id, user_id)
            ).fetchone()
            if split is None:
                return None
            split["participants"] = conn.execute(
                "select position, name, amount_minor from public.split_participants "
                "where split_id=%s order by position",
                (split_id,),
            ).fetchall()
            return split

    # ------------------------------------------------------------------ giveaway box
    def list_boxes(self, user_id: uuid.UUID) -> list[Row]:
        with translate_db_errors(), self._pool.connection() as conn:
            return conn.execute(
                "select currency_code, balance_minor, updated_at from public.giveaway_boxes "
                "where user_id=%s order by currency_code",
                (user_id,),
            ).fetchall()

    def box_balance(self, user_id: uuid.UUID, currency: str) -> int:
        with translate_db_errors(), self._pool.connection() as conn:
            row = conn.execute(
                "select balance_minor from public.giveaway_boxes where user_id=%s and currency_code=%s",
                (user_id, currency),
            ).fetchone()
        return int(row["balance_minor"]) if row else 0

    def list_transactions(
        self,
        user_id: uuid.UUID,
        limit: int,
        cursor: tuple[datetime, uuid.UUID] | None,
        currency: str | None,
    ) -> tuple[list[Row], str | None]:
        sql = (
            "select t.id, t.split_id, t.kind, t.amount_minor, t.balance_after_minor, t.created_at, "
            "b.currency_code from public.giveaway_transactions t "
            "join public.giveaway_boxes b on b.id = t.box_id where t.user_id=%s"
        )
        params: list[Any] = [user_id]
        if currency:
            sql += " and b.currency_code=%s"
            params.append(currency)
        if cursor:
            sql += " and (t.created_at, t.id) < (%s, %s)"
            params += list(cursor)
        sql += " order by t.created_at desc, t.id desc limit %s"
        params.append(limit + 1)
        with translate_db_errors(), self._pool.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        next_cursor = (
            encode_cursor(rows[limit - 1]["created_at"], rows[limit - 1]["id"])
            if len(rows) > limit
            else None
        )
        return rows[:limit], next_cursor
