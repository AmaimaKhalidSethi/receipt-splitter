-- 0002_integrity.sql: triggers that enforce cross-row invariants and immutability.

-- Financial records are append-only: UPDATE is never allowed on splits, participants or the
-- ledger. (DELETE stays possible only so deleting a user can cascade; app roles have no DELETE grant.)
create function public.forbid_update() returns trigger
language plpgsql set search_path = '' as $$
begin
  raise exception 'table % is append-only', tg_table_name using errcode = '23514';
end $$;

create trigger split_records_immutable before update on public.split_records
  for each row execute function public.forbid_update();
create trigger split_participants_immutable before update on public.split_participants
  for each row execute function public.forbid_update();
create trigger giveaway_transactions_immutable before update on public.giveaway_transactions
  for each row execute function public.forbid_update();

-- Receipts: money columns are frozen once written; only soft-delete (deleted_at) may change.
create function public.receipts_guard() returns trigger
language plpgsql set search_path = '' as $$
begin
  if (new.user_id, new.currency_code, new.subtotal_minor, new.tax_minor, new.discount_minor,
      new.tip_minor, new.total_minor, new.merchant, new.receipt_date)
     is distinct from
     (old.user_id, old.currency_code, old.subtotal_minor, old.tax_minor, old.discount_minor,
      old.tip_minor, old.total_minor, old.merchant, old.receipt_date) then
    raise exception 'confirmed receipts are immutable (only deleted_at may change)' using errcode = '23514';
  end if;
  return new;
end $$;
create trigger receipts_guard before update on public.receipts
  for each row execute function public.receipts_guard();

-- Conservation of money, checked at COMMIT (deferred) so a split and its participants can be
-- inserted in any order inside one transaction:
--   participant count matches, sum(amounts) + giveaway = total, every amount within policy bounds.
create function public.check_split_conservation() returns trigger
language plpgsql set search_path = '' as $$
declare
  v_split_id uuid;
  s record;
  agg record;
begin
  -- IF/ELSE (not CASE): PL/pgSQL resolves record fields per statement, so referencing a column
  -- the firing table lacks inside one expression would fail even in the untaken branch.
  if tg_table_name = 'split_records' then v_split_id := new.id; else v_split_id := new.split_id; end if;
  select * into s from public.split_records where id = v_split_id;
  if not found then return null; end if;  -- split deleted in the same transaction (user cascade)
  select count(*) as c, coalesce(sum(amount_minor), 0) as total,
         coalesce(min(amount_minor), 0) as lo, coalesce(max(amount_minor), 0) as hi
    into agg from public.split_participants where split_id = v_split_id;
  if agg.c <> s.participant_count
     or agg.total + s.giveaway_minor <> s.total_minor
     or agg.lo < s.base_share_minor
     or agg.hi > s.base_share_minor + (case s.remainder_policy when 'round_robin' then 1 else 0 end) then
    raise exception 'split % violates conservation of money', v_split_id using errcode = '23514';
  end if;
  return null;
end $$;

create constraint trigger split_conservation_on_split after insert on public.split_records
  deferrable initially deferred for each row execute function public.check_split_conservation();
create constraint trigger split_conservation_on_participant after insert on public.split_participants
  deferrable initially deferred for each row execute function public.check_split_conservation();

-- A receipt with line items must have subtotal = sum(items). Deferred for the same reason.
create function public.check_receipt_subtotal() returns trigger
language plpgsql set search_path = '' as $$
declare
  v_receipt_id uuid;
  r record;
  agg record;
begin
  if tg_table_name = 'receipts' then v_receipt_id := new.id; else v_receipt_id := new.receipt_id; end if;
  select * into r from public.receipts where id = v_receipt_id;
  if not found then return null; end if;
  select count(*) as c, coalesce(sum(line_total_minor), 0) as total
    into agg from public.receipt_items where receipt_id = v_receipt_id;
  if agg.c > 0 and agg.total <> r.subtotal_minor then
    raise exception 'receipt % subtotal does not equal sum of items', v_receipt_id using errcode = '23514';
  end if;
  return null;
end $$;
create constraint trigger receipt_subtotal_on_receipt after insert on public.receipts
  deferrable initially deferred for each row execute function public.check_receipt_subtotal();
create constraint trigger receipt_subtotal_on_item after insert on public.receipt_items
  deferrable initially deferred for each row execute function public.check_receipt_subtotal();
