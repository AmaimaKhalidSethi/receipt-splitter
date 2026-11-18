-- 0003_functions.sql: the only write paths for financial data. Each runs as ONE transaction.
-- They are callable only by the backend role (service_role / postgres), never by browsers.

create function public.create_receipt(
  p_user_id uuid, p_idempotency_key uuid, p_merchant text, p_receipt_date date,
  p_currency text, p_subtotal bigint, p_tax bigint, p_discount bigint, p_tip bigint, p_total bigint,
  p_item_names text[], p_item_quantities integer[], p_item_totals bigint[]
) returns table (receipt_id uuid, replayed boolean)
language plpgsql set search_path = '' as $$
declare
  v_id uuid;
  v_n integer := coalesce(array_length(p_item_names, 1), 0);
begin
  -- 0. Serialise requests carrying the same idempotency key (released at commit/rollback).
  perform pg_advisory_xact_lock(hashtextextended(p_user_id::text || ':' || p_idempotency_key::text, 0));

  select r.id into v_id from public.receipts r
   where r.user_id = p_user_id and r.idempotency_key = p_idempotency_key;
  if found then
    return query select v_id, true;
    return;
  end if;
  if v_n <> coalesce(array_length(p_item_quantities, 1), 0)
     or v_n <> coalesce(array_length(p_item_totals, 1), 0) then
    raise exception 'item arrays must have equal length' using errcode = '22023';
  end if;
  insert into public.receipts (user_id, idempotency_key, merchant, receipt_date, currency_code,
                               subtotal_minor, tax_minor, discount_minor, tip_minor, total_minor)
  values (p_user_id, p_idempotency_key, p_merchant, p_receipt_date, p_currency,
          p_subtotal, p_tax, p_discount, p_tip, p_total)
  returning id into v_id;
  insert into public.receipt_items (receipt_id, position, name, quantity, line_total_minor)
  select v_id, t.ord::integer, t.name, t.qty, t.total
    from unnest(p_item_names, p_item_quantities, p_item_totals) with ordinality as t(name, qty, total, ord);
  return query select v_id, false;
end $$;

create function public.save_split(
  p_user_id uuid, p_receipt_id uuid, p_idempotency_key uuid, p_policy text,
  p_base_share bigint, p_remainder bigint, p_giveaway bigint,
  p_names text[], p_amounts bigint[]
) returns table (split_id uuid, replayed boolean)
language plpgsql set search_path = '' as $$
declare
  v_split_id uuid;
  v_receipt record;
  v_box_id uuid;
  v_balance bigint;
  v_n integer := coalesce(array_length(p_names, 1), 0);
begin
  -- 0. Serialise requests carrying the same idempotency key (released at commit/rollback).
  perform pg_advisory_xact_lock(hashtextextended(p_user_id::text || ':' || p_idempotency_key::text, 0));

  -- 1. Idempotent replay: same key from the same user returns the original result.
  select s.id into v_split_id from public.split_records s
   where s.user_id = p_user_id and s.idempotency_key = p_idempotency_key;
  if found then
    return query select v_split_id, true;
    return;
  end if;

  -- 2. Lock the receipt row (serialises concurrent saves of the same receipt) and check ownership.
  select r.id, r.currency_code, r.total_minor into v_receipt from public.receipts r
   where r.id = p_receipt_id and r.user_id = p_user_id and r.deleted_at is null
   for update;
  if not found then
    raise exception 'receipt_not_found' using errcode = 'P0002';
  end if;
  if v_n = 0 or v_n <> coalesce(array_length(p_amounts, 1), 0) then
    raise exception 'invalid_participants' using errcode = '22023';
  end if;

  -- 3. Insert the split. CHECK constraints + deferred triggers re-verify the arithmetic.
  insert into public.split_records (user_id, receipt_id, currency_code, total_minor, participant_count,
                                    base_share_minor, remainder_minor, giveaway_minor,
                                    remainder_policy, idempotency_key)
  values (p_user_id, p_receipt_id, v_receipt.currency_code, v_receipt.total_minor, v_n,
          p_base_share, p_remainder, p_giveaway, p_policy, p_idempotency_key)
  returning id into v_split_id;

  insert into public.split_participants (split_id, position, name, amount_minor)
  select v_split_id, t.ord::integer, t.name, t.amount
    from unnest(p_names, p_amounts) with ordinality as t(name, amount, ord);

  -- 4. Deposit the remainder. The row lock on the box serialises concurrent deposits, so the
  --    running balance can never be lost to a read-modify-write race.
  if p_giveaway > 0 then
    insert into public.giveaway_boxes (user_id, currency_code)
    values (p_user_id, v_receipt.currency_code)
    on conflict (user_id, currency_code) do nothing;

    select b.id into v_box_id from public.giveaway_boxes b
     where b.user_id = p_user_id and b.currency_code = v_receipt.currency_code
     for update;

    update public.giveaway_boxes set balance_minor = balance_minor + p_giveaway, updated_at = now()
     where id = v_box_id
    returning balance_minor into v_balance;

    insert into public.giveaway_transactions (user_id, box_id, split_id, kind, amount_minor, balance_after_minor)
    values (p_user_id, v_box_id, v_split_id, 'deposit', p_giveaway, v_balance);
  end if;

  return query select v_split_id, false;
end $$;

-- Lock the functions down: only the backend may call them.
revoke all on function public.create_receipt(uuid, uuid, text, date, text, bigint, bigint, bigint, bigint, bigint, text[], integer[], bigint[]) from public;
revoke all on function public.save_split(uuid, uuid, uuid, text, bigint, bigint, bigint, text[], bigint[]) from public;
