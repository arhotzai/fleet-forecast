-- Accounting close (2026-12-17, CASHFLOW_INVOICE_PLAN.md §6): one workbook table, the two new
-- notification kinds, and erase_tenant() covering the table.
--   Accounting_Calendar  (key: Month YYYY-MM; Close_Date, Notes) — a month's close date when it is not
--   working day Close_Working_Day (Config) of the next month.
-- Idempotent (if not exists / drop … if exists / create or replace): safe to run again.

-- Accounting_Calendar  (key: Month)
create table if not exists public.wb_accounting_calendar (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_month text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_month)
);
create index if not exists wb_accounting_calendar_order_idx on public.wb_accounting_calendar(tenant_id, row_no);
drop trigger if exists wb_accounting_calendar_updated_at on public.wb_accounting_calendar;
create trigger wb_accounting_calendar_updated_at before insert or update on public.wb_accounting_calendar
  for each row execute function public.set_updated_at();
alter table public.wb_accounting_calendar enable row level security;
drop policy if exists wb_accounting_calendar_select on public.wb_accounting_calendar;
create policy wb_accounting_calendar_select on public.wb_accounting_calendar for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_accounting_calendar_insert on public.wb_accounting_calendar;
create policy wb_accounting_calendar_insert on public.wb_accounting_calendar for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_accounting_calendar_update on public.wb_accounting_calendar;
create policy wb_accounting_calendar_update on public.wb_accounting_calendar for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_accounting_calendar_delete on public.wb_accounting_calendar;
create policy wb_accounting_calendar_delete on public.wb_accounting_calendar for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_accounting_calendar from anon;
grant select, insert, update, delete on public.wb_accounting_calendar to authenticated;

-- notification kinds: + invoice_not_received (month ended, estimate, no invoice) and month_close_due
alter table public.notifications drop constraint if exists notifications_kind_check;
alter table public.notifications add constraint notifications_kind_check
  check (kind in ('off_lease_gap', 'escalation_due', 'adjustment_due', 'redelivery_due', 'period_ending',
                  'invoice_pending_approval', 'invoice_difference', 'consistency_error',
                  'invoice_not_received', 'month_close_due'));

-- erase_tenant(): as 20261217000100_event_costs.sql, plus Accounting_Calendar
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
  delete from public.wb_accounting_calendar where tenant_id = p_tenant;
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
