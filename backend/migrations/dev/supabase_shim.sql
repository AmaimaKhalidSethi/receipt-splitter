-- LOCAL DEVELOPMENT / CI ONLY. Never run this on a real Supabase project: Supabase already
-- provides the auth schema, auth.uid() and the anon/authenticated/service_role roles.
-- It emulates just enough of them (including Supabase's permissive default grants) so the
-- migrations and RLS policies can be tested against plain PostgreSQL.
do $$ begin
  if not exists (select from pg_roles where rolname = 'anon') then create role anon nologin; end if;
  if not exists (select from pg_roles where rolname = 'authenticated') then create role authenticated nologin; end if;
  if not exists (select from pg_roles where rolname = 'service_role') then create role service_role nologin bypassrls; end if;
end $$;

create schema if not exists auth;
create table if not exists auth.users (id uuid primary key default gen_random_uuid(), email text);
create or replace function auth.uid() returns uuid language sql stable as
  $$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;

grant usage on schema public, auth to anon, authenticated, service_role;
grant select on auth.users to service_role;
-- Mimic Supabase: new public tables/functions are granted broadly by default.
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
alter default privileges in schema public grant all on functions to anon, authenticated, service_role;
