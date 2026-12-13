-- Special provisions (2026-12-13): two new workbook tables + erase_tenant() covering them.
-- Idempotent (if not exists / drop … if exists / create or replace): safe to run again.
--   Lease_Provisions  (key: Lease_ID, Provision_ID) — lease-specific clauses, e.g. rent reduction
--   Unit_Movements    (key: Unit_ID, Installed_Date) — engine / APU installations and removals

-- Lease_Provisions  (key: Lease_ID, Provision_ID)
create table if not exists public.wb_lease_provisions (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_lease_id text not null default '',
  k_provision_id text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_lease_id, k_provision_id)
);
create index if not exists wb_lease_provisions_order_idx on public.wb_lease_provisions(tenant_id, row_no);
drop trigger if exists wb_lease_provisions_updated_at on public.wb_lease_provisions;
create trigger wb_lease_provisions_updated_at before insert or update on public.wb_lease_provisions
  for each row execute function public.set_updated_at();
alter table public.wb_lease_provisions enable row level security;
drop policy if exists wb_lease_provisions_select on public.wb_lease_provisions;
create policy wb_lease_provisions_select on public.wb_lease_provisions for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_lease_provisions_insert on public.wb_lease_provisions;
create policy wb_lease_provisions_insert on public.wb_lease_provisions for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_lease_provisions_update on public.wb_lease_provisions;
create policy wb_lease_provisions_update on public.wb_lease_provisions for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_lease_provisions_delete on public.wb_lease_provisions;
create policy wb_lease_provisions_delete on public.wb_lease_provisions for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_lease_provisions from anon;
grant select, insert, update, delete on public.wb_lease_provisions to authenticated;

-- Unit_Movements  (key: Unit_ID, Installed_Date)
create table if not exists public.wb_unit_movements (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_unit_id text not null default '',
  k_installed_date text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_unit_id, k_installed_date)
);
create index if not exists wb_unit_movements_order_idx on public.wb_unit_movements(tenant_id, row_no);
drop trigger if exists wb_unit_movements_updated_at on public.wb_unit_movements;
create trigger wb_unit_movements_updated_at before insert or update on public.wb_unit_movements
  for each row execute function public.set_updated_at();
alter table public.wb_unit_movements enable row level security;
drop policy if exists wb_unit_movements_select on public.wb_unit_movements;
create policy wb_unit_movements_select on public.wb_unit_movements for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_unit_movements_insert on public.wb_unit_movements;
create policy wb_unit_movements_insert on public.wb_unit_movements for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_unit_movements_update on public.wb_unit_movements;
create policy wb_unit_movements_update on public.wb_unit_movements for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_unit_movements_delete on public.wb_unit_movements;
create policy wb_unit_movements_delete on public.wb_unit_movements for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_unit_movements from anon;
grant select, insert, update, delete on public.wb_unit_movements to authenticated;

-- erase_tenant(): same as 20261207000400_erase.sql, plus the two tables above
create or replace function public.erase_tenant(p_tenant uuid)
returns void
language plpgsql security definer set search_path = public
as $$
declare
  v_uid uuid := auth.uid();
  v_at  timestamptz := now();
begin
  if v_uid is null or not exists (
      select 1 from public.tenant_members
       where tenant_id = p_tenant and user_id = v_uid and role = 'owner') then
    raise exception 'not the owner of this workspace' using errcode = '42501';
  end if;
  delete from public.wb_config where tenant_id = p_tenant;
  delete from public.wb_unit_types where tenant_id = p_tenant;
  delete from public.wb_events where tenant_id = p_tenant;
  delete from public.wb_event_links where tenant_id = p_tenant;
  delete from public.wb_fleet where tenant_id = p_tenant;
  delete from public.wb_components where tenant_id = p_tenant;
  delete from public.wb_utilization where tenant_id = p_tenant;
  delete from public.wb_llp_registry where tenant_id = p_tenant;
  delete from public.wb_unit_status where tenant_id = p_tenant;
  delete from public.wb_settings where tenant_id = p_tenant;
  delete from public.wb_lists where tenant_id = p_tenant;
  delete from public.wb_historic_utilization where tenant_id = p_tenant;
  delete from public.wb_event_history where tenant_id = p_tenant;
  delete from public.wb_derate where tenant_id = p_tenant;
  delete from public.wb_leases where tenant_id = p_tenant;
  delete from public.wb_lease_periods where tenant_id = p_tenant;
  delete from public.wb_lease_events where tenant_id = p_tenant;
  delete from public.wb_rate_history where tenant_id = p_tenant;
  delete from public.wb_rate_tables where tenant_id = p_tenant;
  delete from public.wb_mr_opening_balances where tenant_id = p_tenant;
  delete from public.wb_mr_ledger where tenant_id = p_tenant;
  delete from public.wb_lease_provisions where tenant_id = p_tenant;
  delete from public.wb_unit_movements where tenant_id = p_tenant;
  delete from public.invoice_lines where tenant_id = p_tenant;
  delete from public.tenant_sheets where tenant_id = p_tenant;
  delete from public.documents where tenant_id = p_tenant;
  delete from public.notifications where tenant_id = p_tenant;
  delete from public.audit_log where tenant_id = p_tenant;
  insert into public.audit_log (tenant_id, user_id, at, action, detail)
  values (p_tenant, v_uid, v_at, 'erase', 'tenant erased at ' || to_char(v_at at time zone 'UTC',
          'YYYY-MM-DD"T"HH24:MI:SS"Z"'));
  update public.tenants set last_updated_at = null, as_of_date = null where id = p_tenant;
end $$;

revoke all on function public.erase_tenant(uuid) from public, anon;
grant execute on function public.erase_tenant(uuid) to authenticated;
