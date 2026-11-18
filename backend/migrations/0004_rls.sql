-- 0004_rls.sql: Row Level Security + least-privilege grants.
-- Supabase grants ALL on new public tables to anon/authenticated by default, so we revoke first.
-- Browsers never write financial rows; FastAPI does (as a trusted role). RLS is defence in depth
-- for any direct read path and a safety net if a grant is ever widened by mistake.

alter table public.currencies           enable row level security;
alter table public.receipts             enable row level security;
alter table public.receipt_items        enable row level security;
alter table public.split_records        enable row level security;
alter table public.split_participants   enable row level security;
alter table public.giveaway_boxes       enable row level security;
alter table public.giveaway_transactions enable row level security;

revoke all on public.currencies, public.receipts, public.receipt_items, public.split_records,
  public.split_participants, public.giveaway_boxes, public.giveaway_transactions
  from anon, authenticated;
grant select on public.currencies to anon, authenticated;
grant select on public.receipts, public.receipt_items, public.split_records,
  public.split_participants, public.giveaway_boxes, public.giveaway_transactions to authenticated;

create policy currencies_read on public.currencies for select to anon, authenticated using (true);

-- (select auth.uid()) is evaluated once per statement, not once per row (Supabase performance advice).
create policy receipts_owner_read on public.receipts for select to authenticated
  using (user_id = (select auth.uid()) and deleted_at is null);
create policy receipt_items_owner_read on public.receipt_items for select to authenticated
  using (exists (select 1 from public.receipts r
                 where r.id = receipt_id and r.user_id = (select auth.uid()) and r.deleted_at is null));
create policy split_records_owner_read on public.split_records for select to authenticated
  using (user_id = (select auth.uid()));
create policy split_participants_owner_read on public.split_participants for select to authenticated
  using (exists (select 1 from public.split_records s
                 where s.id = split_id and s.user_id = (select auth.uid())));
create policy giveaway_boxes_owner_read on public.giveaway_boxes for select to authenticated
  using (user_id = (select auth.uid()));
create policy giveaway_tx_owner_read on public.giveaway_transactions for select to authenticated
  using (user_id = (select auth.uid()));
-- No INSERT/UPDATE/DELETE policies exist for anon/authenticated: those operations are denied.

revoke all on function public.create_receipt(uuid, uuid, text, date, text, bigint, bigint, bigint, bigint, bigint, text[], integer[], bigint[]) from anon, authenticated;
revoke all on function public.save_split(uuid, uuid, uuid, text, bigint, bigint, bigint, text[], bigint[]) from anon, authenticated;
grant execute on function public.create_receipt(uuid, uuid, text, date, text, bigint, bigint, bigint, bigint, bigint, text[], integer[], bigint[]) to service_role;
grant execute on function public.save_split(uuid, uuid, uuid, text, bigint, bigint, bigint, text[], bigint[]) to service_role;
