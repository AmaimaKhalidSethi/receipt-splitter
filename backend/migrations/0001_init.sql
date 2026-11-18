-- 0001_init.sql: core schema. All money is BIGINT minor units; the database re-checks every
-- invariant the Python financial engine enforces (defence in depth: never trust one layer).
-- Runs on Supabase (needs auth.users) or on local Postgres with migrations/dev/supabase_shim.sql.

create table public.currencies (
  code                text primary key check (code ~ '^[A-Z]{3}$'),
  minor_unit_exponent smallint not null check (minor_unit_exponent between 0 and 4),
  is_active           boolean not null default false
);
-- Keep in sync with app/services/financial_engine/currency.py (a DB test compares them).
insert into public.currencies (code, minor_unit_exponent, is_active) values
  ('PKR', 2, true), ('USD', 2, true), ('EUR', 2, false), ('JPY', 0, false), ('KWD', 3, false);

create table public.receipts (
  id              uuid primary key default gen_random_uuid(),
  user_id         uuid not null references auth.users (id) on delete cascade,
  merchant        text check (merchant is null or char_length(merchant) between 1 and 200),
  receipt_date    date check (receipt_date is null or receipt_date between date '2000-01-01' and date '2100-12-31'),
  currency_code   text not null references public.currencies (code),
  subtotal_minor  bigint not null check (subtotal_minor between 0 and 1000000000000),
  tax_minor       bigint not null default 0 check (tax_minor between 0 and 1000000000000),
  discount_minor  bigint not null default 0 check (discount_minor between 0 and 1000000000000),
  tip_minor       bigint not null default 0 check (tip_minor between 0 and 1000000000000),
  total_minor     bigint not null check (total_minor between 1 and 1000000000000),
  idempotency_key uuid,
  deleted_at      timestamptz,
  created_at      timestamptz not null default now(),
  constraint receipts_total_formula
    check (total_minor = subtotal_minor + tax_minor + tip_minor - discount_minor),
  constraint receipts_id_user_unique unique (id, user_id),
  constraint receipts_idempotency_unique unique (user_id, idempotency_key)
);
create index receipts_user_created_idx on public.receipts (user_id, created_at desc)
  where deleted_at is null;

create table public.receipt_items (
  id               uuid primary key default gen_random_uuid(),
  receipt_id       uuid not null references public.receipts (id) on delete cascade,
  position         integer not null check (position >= 1),
  name             text not null check (char_length(name) between 1 and 200),
  quantity         integer not null default 1 check (quantity between 1 and 10000),
  line_total_minor bigint not null check (line_total_minor between 0 and 1000000000000),
  constraint receipt_items_position_unique unique (receipt_id, position)  -- duplicates allowed, by position
);

create table public.giveaway_boxes (
  id            uuid primary key default gen_random_uuid(),
  user_id       uuid not null references auth.users (id) on delete cascade,
  currency_code text not null references public.currencies (code),
  balance_minor bigint not null default 0 check (balance_minor >= 0),
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now(),
  constraint giveaway_boxes_user_currency_unique unique (user_id, currency_code),
  constraint giveaway_boxes_id_user_unique unique (id, user_id)
);

create table public.split_records (
  id               uuid primary key default gen_random_uuid(),
  user_id          uuid not null references auth.users (id) on delete cascade,
  receipt_id       uuid not null,
  currency_code    text not null references public.currencies (code),
  total_minor      bigint not null check (total_minor between 1 and 1000000000000),
  participant_count integer not null check (participant_count between 1 and 1000),
  base_share_minor bigint not null check (base_share_minor >= 0),
  remainder_minor  bigint not null check (remainder_minor >= 0),
  giveaway_minor   bigint not null check (giveaway_minor >= 0),
  remainder_policy text not null check (remainder_policy in ('giveaway_box', 'round_robin')),
  idempotency_key  uuid not null,
  created_at       timestamptz not null default now(),
  -- Euclidean division: total = base*n + r with 0 <= r < n
  constraint split_euclid check (
    total_minor = base_share_minor * participant_count + remainder_minor
    and remainder_minor < participant_count),
  constraint split_policy_giveaway check (
    (remainder_policy = 'giveaway_box' and giveaway_minor = remainder_minor)
    or (remainder_policy = 'round_robin' and giveaway_minor = 0)),
  constraint split_one_per_receipt unique (receipt_id),
  constraint split_idempotency_unique unique (user_id, idempotency_key),
  constraint split_id_user_unique unique (id, user_id),
  -- Same-owner guarantee: a split can only reference a receipt owned by the same user.
  -- NO ACTION (not CASCADE/RESTRICT) so deleting a whole user still cascades cleanly.
  constraint split_receipt_owner_fk foreign key (receipt_id, user_id)
    references public.receipts (id, user_id)
);
create index split_records_user_created_idx on public.split_records (user_id, created_at desc);

create table public.split_participants (
  id           uuid primary key default gen_random_uuid(),
  split_id     uuid not null references public.split_records (id) on delete cascade,
  position     integer not null check (position >= 1),
  name         text not null check (char_length(name) between 1 and 100),
  amount_minor bigint not null check (amount_minor >= 0),
  constraint split_participants_position_unique unique (split_id, position)
);

create table public.giveaway_transactions (
  id                  uuid primary key default gen_random_uuid(),
  user_id             uuid not null references auth.users (id) on delete cascade,
  box_id              uuid not null,
  split_id            uuid not null references public.split_records (id) on delete cascade,
  kind                text not null default 'deposit' check (kind in ('deposit')),
  amount_minor        bigint not null check (amount_minor > 0),
  balance_after_minor bigint not null check (balance_after_minor >= amount_minor),
  created_at          timestamptz not null default now(),
  constraint giveaway_tx_one_per_split unique (split_id),  -- a split can deposit at most once
  constraint giveaway_tx_box_owner_fk foreign key (box_id, user_id)
    references public.giveaway_boxes (id, user_id)
);
create index giveaway_tx_box_created_idx on public.giveaway_transactions (box_id, created_at desc, id desc);
create index giveaway_tx_user_created_idx on public.giveaway_transactions (user_id, created_at desc, id desc);
