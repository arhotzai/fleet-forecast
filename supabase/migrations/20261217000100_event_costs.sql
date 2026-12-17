-- Event costs (2026-12-17): one workbook table + erase_tenant() covering it.
--   Event_Costs  (key: Unit_Kind, Unit_Type, Event_ID, Active_From_Year) — cost of a shop visit per
--   unit kind / type / event, escalated yearly; the row with the latest Active_From_Year <= the visit
--   year applies (older rows are the history). Blank Unit_Type = every type of that kind.
-- Idempotent (if not exists / drop … if exists / create or replace): safe to run again.

-- Event_Costs  (key: Unit_Kind, Unit_Type, Event_ID, Active_From_Year)
create table if not exists public.wb_event_costs (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_unit_kind text not null default '',
  k_unit_type text not null default '',
  k_event_id text not null default '',
  k_active_from_year text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_unit_kind, k_unit_type, k_event_id, k_active_from_year)
);
create index if not exists wb_event_costs_order_idx on public.wb_event_costs(tenant_id, row_no);
drop trigger if exists wb_event_costs_updated_at on public.wb_event_costs;
create trigger wb_event_costs_updated_at before insert or update on public.wb_event_costs
  for each row execute function public.set_updated_at();
alter table public.wb_event_costs enable row level security;
drop policy if exists wb_event_costs_select on public.wb_event_costs;
create policy wb_event_costs_select on public.wb_event_costs for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_event_costs_insert on public.wb_event_costs;
create policy wb_event_costs_insert on public.wb_event_costs for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_event_costs_update on public.wb_event_costs;
create policy wb_event_costs_update on public.wb_event_costs for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_event_costs_delete on public.wb_event_costs;
create policy wb_event_costs_delete on public.wb_event_costs for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_event_costs from anon;
grant select, insert, update, delete on public.wb_event_costs to authenticated;

-- erase_tenant(): as 20261215000100_llp_catalog.sql, plus Event_Costs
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
  delete from public.wb_event_costs where tenant_id = p_tenant;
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
