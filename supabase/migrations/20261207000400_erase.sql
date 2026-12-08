-- erase_tenant(): "Erase everything" (SCHEMA §2). Deletes every row of the tenant and
-- the audit trail, leaves ONE audit line, and resets last_updated_at / as_of_date (the
-- tenant + owner membership stay, so the user can save again). Owner only.
-- Storage files are deleted by the backend through the Storage API BEFORE this call
-- (Supabase does not remove the file bytes when storage.objects rows are deleted in SQL).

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
