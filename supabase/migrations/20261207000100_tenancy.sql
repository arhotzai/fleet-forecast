-- Fleet Forecast data platform — workspace (tenant) layer. SCHEMA.md §3, §5.1.
-- NOT APPLIED to the live project yet: see supabase/migrations/README.md.

create extension if not exists pgcrypto;

-- ── tenants / members / audit ────────────────────────────────────────────────
create table if not exists public.tenants (
  id               uuid primary key default gen_random_uuid(),
  name             text not null default 'My workspace',
  created_at       timestamptz not null default now(),
  last_updated_at  timestamptz,            -- null = no saved database (never saved / erased)
  as_of_date       date,
  updated_at       timestamptz not null default now()
);

create table if not exists public.tenant_members (
  tenant_id   uuid not null references public.tenants(id) on delete cascade,
  user_id     uuid not null references auth.users(id) on delete cascade,
  role        text not null default 'owner' check (role in ('owner', 'admin', 'member')),
  created_at  timestamptz not null default now(),
  primary key (tenant_id, user_id)
);
create index if not exists tenant_members_user_idx on public.tenant_members(user_id);

create table if not exists public.audit_log (
  id         bigserial primary key,
  tenant_id  uuid not null references public.tenants(id) on delete cascade,
  user_id    uuid default auth.uid(),
  at         timestamptz not null default now(),
  action     text not null,
  detail     text
);
create index if not exists audit_log_tenant_idx on public.audit_log(tenant_id, id);

-- column order + row count of each stored sheet (jsonb does not keep key order, and the
-- Excel export must reproduce the sheet exactly).
create table if not exists public.tenant_sheets (
  tenant_id   uuid not null references public.tenants(id) on delete cascade,
  sheet       text not null,
  position    integer not null,
  columns     jsonb not null default '[]'::jsonb,
  row_count   integer not null default 0,
  updated_at  timestamptz not null default now(),
  primary key (tenant_id, sheet)
);

-- ── updated_at trigger ───────────────────────────────────────────────────────
create or replace function public.set_updated_at() returns trigger
language plpgsql as $$
begin
  new.updated_at := now();
  return new;
end $$;

drop trigger if exists tenants_updated_at on public.tenants;
create trigger tenants_updated_at before update on public.tenants
  for each row execute function public.set_updated_at();
drop trigger if exists tenant_sheets_updated_at on public.tenant_sheets;
create trigger tenant_sheets_updated_at before insert or update on public.tenant_sheets
  for each row execute function public.set_updated_at();

-- ── Row Level Security ───────────────────────────────────────────────────────
alter table public.tenants        enable row level security;
alter table public.tenant_members enable row level security;
alter table public.audit_log      enable row level security;
alter table public.tenant_sheets  enable row level security;

-- tenants: members see/update their tenant; creation only via create_tenant();
-- deletion by the owner only.
drop policy if exists tenants_select on public.tenants;
create policy tenants_select on public.tenants for select to authenticated
  using (id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists tenants_update on public.tenants;
create policy tenants_update on public.tenants for update to authenticated
  using (id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists tenants_delete on public.tenants;
create policy tenants_delete on public.tenants for delete to authenticated
  using (id in (select tenant_id from public.tenant_members
                where user_id = auth.uid() and role = 'owner'));

-- tenant_members: a user sees only their own memberships (no self-reference → no RLS
-- recursion). v1 = owner only; memberships are written by create_tenant() only.
drop policy if exists tenant_members_select on public.tenant_members;
create policy tenant_members_select on public.tenant_members for select to authenticated
  using (user_id = auth.uid());

-- audit_log: append-only (select + insert; no update/delete policy).
drop policy if exists audit_log_select on public.audit_log;
create policy audit_log_select on public.audit_log for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists audit_log_insert on public.audit_log;
create policy audit_log_insert on public.audit_log for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid())
              and user_id = auth.uid());

drop policy if exists tenant_sheets_select on public.tenant_sheets;
create policy tenant_sheets_select on public.tenant_sheets for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists tenant_sheets_insert on public.tenant_sheets;
create policy tenant_sheets_insert on public.tenant_sheets for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists tenant_sheets_update on public.tenant_sheets;
create policy tenant_sheets_update on public.tenant_sheets for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists tenant_sheets_delete on public.tenant_sheets;
create policy tenant_sheets_delete on public.tenant_sheets for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));

revoke all on public.tenants, public.tenant_members, public.audit_log, public.tenant_sheets from anon;
grant select, update, delete on public.tenants to authenticated;
grant select on public.tenant_members to authenticated;
grant select, insert on public.audit_log to authenticated;
grant usage, select on sequence public.audit_log_id_seq to authenticated;
grant select, insert, update, delete on public.tenant_sheets to authenticated;

-- ── create_tenant(): tenant + owner membership for the caller ────────────────
-- Idempotent: v1 has one workspace per user, so an existing one is returned.
create or replace function public.create_tenant(p_name text default 'My workspace')
returns uuid
language plpgsql security definer set search_path = public
as $$
declare
  v_uid uuid := auth.uid();
  v_tid uuid;
begin
  if v_uid is null then
    raise exception 'not authenticated' using errcode = '42501';
  end if;
  perform pg_advisory_xact_lock(hashtext('create_tenant:' || v_uid::text));
  select tenant_id into v_tid from public.tenant_members
   where user_id = v_uid order by created_at limit 1;
  if v_tid is not null then
    return v_tid;
  end if;
  insert into public.tenants (name)
  values (coalesce(nullif(btrim(p_name), ''), 'My workspace'))
  returning id into v_tid;
  insert into public.tenant_members (tenant_id, user_id, role) values (v_tid, v_uid, 'owner');
  insert into public.audit_log (tenant_id, user_id, action, detail)
  values (v_tid, v_uid, 'tenant_created', coalesce(p_name, ''));
  return v_tid;
end $$;

revoke all on function public.create_tenant(text) from public, anon;
grant execute on function public.create_tenant(text) to authenticated;
