-- LLP catalogue (2026-12-15): two workbook tables + erase_tenant() covering them.
--   Thrust_Map  (key: Aircraft_Type, Engine_Type) — the thrust an engine type runs at on each aircraft type
-- Idempotent (if not exists / drop … if exists / create or replace): safe to run again.
--   LLP_Catalog  (key: Engine_Type, LLP_PN, Thrust) — manufacturer life limits and catalogue prices of LLPs

-- LLP_Catalog  (key: Engine_Type, LLP_PN, Thrust)
create table if not exists public.wb_llp_catalog (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_engine_type text not null default '',
  k_llp_pn text not null default '',
  k_thrust text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_engine_type, k_llp_pn, k_thrust)
);
create index if not exists wb_llp_catalog_order_idx on public.wb_llp_catalog(tenant_id, row_no);
drop trigger if exists wb_llp_catalog_updated_at on public.wb_llp_catalog;
create trigger wb_llp_catalog_updated_at before insert or update on public.wb_llp_catalog
  for each row execute function public.set_updated_at();
alter table public.wb_llp_catalog enable row level security;
drop policy if exists wb_llp_catalog_select on public.wb_llp_catalog;
create policy wb_llp_catalog_select on public.wb_llp_catalog for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_llp_catalog_insert on public.wb_llp_catalog;
create policy wb_llp_catalog_insert on public.wb_llp_catalog for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_llp_catalog_update on public.wb_llp_catalog;
create policy wb_llp_catalog_update on public.wb_llp_catalog for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_llp_catalog_delete on public.wb_llp_catalog;
create policy wb_llp_catalog_delete on public.wb_llp_catalog for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_llp_catalog from anon;
grant select, insert, update, delete on public.wb_llp_catalog to authenticated;

-- Thrust_Map  (key: Aircraft_Type, Engine_Type)
create table if not exists public.wb_thrust_map (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_aircraft_type text not null default '',
  k_engine_type text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_aircraft_type, k_engine_type)
);
create index if not exists wb_thrust_map_order_idx on public.wb_thrust_map(tenant_id, row_no);
drop trigger if exists wb_thrust_map_updated_at on public.wb_thrust_map;
create trigger wb_thrust_map_updated_at before insert or update on public.wb_thrust_map
  for each row execute function public.set_updated_at();
alter table public.wb_thrust_map enable row level security;
drop policy if exists wb_thrust_map_select on public.wb_thrust_map;
create policy wb_thrust_map_select on public.wb_thrust_map for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_thrust_map_insert on public.wb_thrust_map;
create policy wb_thrust_map_insert on public.wb_thrust_map for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_thrust_map_update on public.wb_thrust_map;
create policy wb_thrust_map_update on public.wb_thrust_map for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_thrust_map_delete on public.wb_thrust_map;
create policy wb_thrust_map_delete on public.wb_thrust_map for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_thrust_map from anon;
grant select, insert, update, delete on public.wb_thrust_map to authenticated;

-- erase_tenant(): as 20261213000100_provisions.sql, plus LLP_Catalog and Thrust_Map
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
  delete from public.wb_llp_catalog where tenant_id = p_tenant;
  delete from public.wb_thrust_map where tenant_id = p_tenant;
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
