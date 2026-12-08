-- One table per Excel sheet (SCHEMA.md §5). GENERATED from src/fleet_erp/store/schema.py
-- (tests/store/test_migrations.py checks they stay in sync).
-- Layout: tenant_id + key columns k_<col> (text, '' = blank) = primary key; row_no = row
-- order in the sheet; data = the full row {column: value} exactly as in Excel (dates as
-- {"$dt": iso}); updated_at.

-- Config  (key: Setting)
create table if not exists public.wb_config (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_setting text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_setting)
);
create index if not exists wb_config_order_idx on public.wb_config(tenant_id, row_no);
drop trigger if exists wb_config_updated_at on public.wb_config;
create trigger wb_config_updated_at before insert or update on public.wb_config
  for each row execute function public.set_updated_at();
alter table public.wb_config enable row level security;
drop policy if exists wb_config_select on public.wb_config;
create policy wb_config_select on public.wb_config for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_config_insert on public.wb_config;
create policy wb_config_insert on public.wb_config for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_config_update on public.wb_config;
create policy wb_config_update on public.wb_config for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_config_delete on public.wb_config;
create policy wb_config_delete on public.wb_config for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_config from anon;
grant select, insert, update, delete on public.wb_config to authenticated;

-- Unit_Types  (key: Unit_Kind, Unit_Type)
create table if not exists public.wb_unit_types (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_unit_kind text not null default '',
  k_unit_type text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_unit_kind, k_unit_type)
);
create index if not exists wb_unit_types_order_idx on public.wb_unit_types(tenant_id, row_no);
drop trigger if exists wb_unit_types_updated_at on public.wb_unit_types;
create trigger wb_unit_types_updated_at before insert or update on public.wb_unit_types
  for each row execute function public.set_updated_at();
alter table public.wb_unit_types enable row level security;
drop policy if exists wb_unit_types_select on public.wb_unit_types;
create policy wb_unit_types_select on public.wb_unit_types for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_unit_types_insert on public.wb_unit_types;
create policy wb_unit_types_insert on public.wb_unit_types for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_unit_types_update on public.wb_unit_types;
create policy wb_unit_types_update on public.wb_unit_types for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_unit_types_delete on public.wb_unit_types;
create policy wb_unit_types_delete on public.wb_unit_types for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_unit_types from anon;
grant select, insert, update, delete on public.wb_unit_types to authenticated;

-- Events  (key: Unit_Kind, Unit_Type, Event_ID)
create table if not exists public.wb_events (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_unit_kind text not null default '',
  k_unit_type text not null default '',
  k_event_id text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_unit_kind, k_unit_type, k_event_id)
);
create index if not exists wb_events_order_idx on public.wb_events(tenant_id, row_no);
drop trigger if exists wb_events_updated_at on public.wb_events;
create trigger wb_events_updated_at before insert or update on public.wb_events
  for each row execute function public.set_updated_at();
alter table public.wb_events enable row level security;
drop policy if exists wb_events_select on public.wb_events;
create policy wb_events_select on public.wb_events for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_events_insert on public.wb_events;
create policy wb_events_insert on public.wb_events for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_events_update on public.wb_events;
create policy wb_events_update on public.wb_events for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_events_delete on public.wb_events;
create policy wb_events_delete on public.wb_events for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_events from anon;
grant select, insert, update, delete on public.wb_events to authenticated;

-- Event_Links  (key: Unit_Type, Source_Event, Target_Event)
create table if not exists public.wb_event_links (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_unit_type text not null default '',
  k_source_event text not null default '',
  k_target_event text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_unit_type, k_source_event, k_target_event)
);
create index if not exists wb_event_links_order_idx on public.wb_event_links(tenant_id, row_no);
drop trigger if exists wb_event_links_updated_at on public.wb_event_links;
create trigger wb_event_links_updated_at before insert or update on public.wb_event_links
  for each row execute function public.set_updated_at();
alter table public.wb_event_links enable row level security;
drop policy if exists wb_event_links_select on public.wb_event_links;
create policy wb_event_links_select on public.wb_event_links for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_event_links_insert on public.wb_event_links;
create policy wb_event_links_insert on public.wb_event_links for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_event_links_update on public.wb_event_links;
create policy wb_event_links_update on public.wb_event_links for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_event_links_delete on public.wb_event_links;
create policy wb_event_links_delete on public.wb_event_links for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_event_links from anon;
grant select, insert, update, delete on public.wb_event_links to authenticated;

-- Fleet  (key: Tail)
create table if not exists public.wb_fleet (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_tail text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_tail)
);
create index if not exists wb_fleet_order_idx on public.wb_fleet(tenant_id, row_no);
drop trigger if exists wb_fleet_updated_at on public.wb_fleet;
create trigger wb_fleet_updated_at before insert or update on public.wb_fleet
  for each row execute function public.set_updated_at();
alter table public.wb_fleet enable row level security;
drop policy if exists wb_fleet_select on public.wb_fleet;
create policy wb_fleet_select on public.wb_fleet for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_fleet_insert on public.wb_fleet;
create policy wb_fleet_insert on public.wb_fleet for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_fleet_update on public.wb_fleet;
create policy wb_fleet_update on public.wb_fleet for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_fleet_delete on public.wb_fleet;
create policy wb_fleet_delete on public.wb_fleet for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_fleet from anon;
grant select, insert, update, delete on public.wb_fleet to authenticated;

-- Components  (key: Component_ID)
create table if not exists public.wb_components (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_component_id text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_component_id)
);
create index if not exists wb_components_order_idx on public.wb_components(tenant_id, row_no);
drop trigger if exists wb_components_updated_at on public.wb_components;
create trigger wb_components_updated_at before insert or update on public.wb_components
  for each row execute function public.set_updated_at();
alter table public.wb_components enable row level security;
drop policy if exists wb_components_select on public.wb_components;
create policy wb_components_select on public.wb_components for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_components_insert on public.wb_components;
create policy wb_components_insert on public.wb_components for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_components_update on public.wb_components;
create policy wb_components_update on public.wb_components for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_components_delete on public.wb_components;
create policy wb_components_delete on public.wb_components for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_components from anon;
grant select, insert, update, delete on public.wb_components to authenticated;

-- Utilization  (key: Unit_ID)
create table if not exists public.wb_utilization (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_unit_id text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_unit_id)
);
create index if not exists wb_utilization_order_idx on public.wb_utilization(tenant_id, row_no);
drop trigger if exists wb_utilization_updated_at on public.wb_utilization;
create trigger wb_utilization_updated_at before insert or update on public.wb_utilization
  for each row execute function public.set_updated_at();
alter table public.wb_utilization enable row level security;
drop policy if exists wb_utilization_select on public.wb_utilization;
create policy wb_utilization_select on public.wb_utilization for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_utilization_insert on public.wb_utilization;
create policy wb_utilization_insert on public.wb_utilization for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_utilization_update on public.wb_utilization;
create policy wb_utilization_update on public.wb_utilization for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_utilization_delete on public.wb_utilization;
create policy wb_utilization_delete on public.wb_utilization for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_utilization from anon;
grant select, insert, update, delete on public.wb_utilization to authenticated;

-- LLP_Registry  (key: Unit_ID, LLP_PN, LLP_SN)
create table if not exists public.wb_llp_registry (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_unit_id text not null default '',
  k_llp_pn text not null default '',
  k_llp_sn text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_unit_id, k_llp_pn, k_llp_sn)
);
create index if not exists wb_llp_registry_order_idx on public.wb_llp_registry(tenant_id, row_no);
drop trigger if exists wb_llp_registry_updated_at on public.wb_llp_registry;
create trigger wb_llp_registry_updated_at before insert or update on public.wb_llp_registry
  for each row execute function public.set_updated_at();
alter table public.wb_llp_registry enable row level security;
drop policy if exists wb_llp_registry_select on public.wb_llp_registry;
create policy wb_llp_registry_select on public.wb_llp_registry for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_llp_registry_insert on public.wb_llp_registry;
create policy wb_llp_registry_insert on public.wb_llp_registry for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_llp_registry_update on public.wb_llp_registry;
create policy wb_llp_registry_update on public.wb_llp_registry for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_llp_registry_delete on public.wb_llp_registry;
create policy wb_llp_registry_delete on public.wb_llp_registry for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_llp_registry from anon;
grant select, insert, update, delete on public.wb_llp_registry to authenticated;

-- Unit_Status  (key: Unit_ID, Event_ID)
create table if not exists public.wb_unit_status (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_unit_id text not null default '',
  k_event_id text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_unit_id, k_event_id)
);
create index if not exists wb_unit_status_order_idx on public.wb_unit_status(tenant_id, row_no);
drop trigger if exists wb_unit_status_updated_at on public.wb_unit_status;
create trigger wb_unit_status_updated_at before insert or update on public.wb_unit_status
  for each row execute function public.set_updated_at();
alter table public.wb_unit_status enable row level security;
drop policy if exists wb_unit_status_select on public.wb_unit_status;
create policy wb_unit_status_select on public.wb_unit_status for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_unit_status_insert on public.wb_unit_status;
create policy wb_unit_status_insert on public.wb_unit_status for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_unit_status_update on public.wb_unit_status;
create policy wb_unit_status_update on public.wb_unit_status for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_unit_status_delete on public.wb_unit_status;
create policy wb_unit_status_delete on public.wb_unit_status for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_unit_status from anon;
grant select, insert, update, delete on public.wb_unit_status to authenticated;

-- Settings  (key: _Row)
create table if not exists public.wb_settings (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_row text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_row)
);
create index if not exists wb_settings_order_idx on public.wb_settings(tenant_id, row_no);
drop trigger if exists wb_settings_updated_at on public.wb_settings;
create trigger wb_settings_updated_at before insert or update on public.wb_settings
  for each row execute function public.set_updated_at();
alter table public.wb_settings enable row level security;
drop policy if exists wb_settings_select on public.wb_settings;
create policy wb_settings_select on public.wb_settings for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_settings_insert on public.wb_settings;
create policy wb_settings_insert on public.wb_settings for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_settings_update on public.wb_settings;
create policy wb_settings_update on public.wb_settings for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_settings_delete on public.wb_settings;
create policy wb_settings_delete on public.wb_settings for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_settings from anon;
grant select, insert, update, delete on public.wb_settings to authenticated;

-- _Lists  (key: _Row)
create table if not exists public.wb_lists (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_row text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_row)
);
create index if not exists wb_lists_order_idx on public.wb_lists(tenant_id, row_no);
drop trigger if exists wb_lists_updated_at on public.wb_lists;
create trigger wb_lists_updated_at before insert or update on public.wb_lists
  for each row execute function public.set_updated_at();
alter table public.wb_lists enable row level security;
drop policy if exists wb_lists_select on public.wb_lists;
create policy wb_lists_select on public.wb_lists for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_lists_insert on public.wb_lists;
create policy wb_lists_insert on public.wb_lists for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_lists_update on public.wb_lists;
create policy wb_lists_update on public.wb_lists for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_lists_delete on public.wb_lists;
create policy wb_lists_delete on public.wb_lists for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_lists from anon;
grant select, insert, update, delete on public.wb_lists to authenticated;

-- Historic_Utilization  (key: Tail, Year, Month)
create table if not exists public.wb_historic_utilization (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_tail text not null default '',
  k_year text not null default '',
  k_month text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_tail, k_year, k_month)
);
create index if not exists wb_historic_utilization_order_idx on public.wb_historic_utilization(tenant_id, row_no);
drop trigger if exists wb_historic_utilization_updated_at on public.wb_historic_utilization;
create trigger wb_historic_utilization_updated_at before insert or update on public.wb_historic_utilization
  for each row execute function public.set_updated_at();
alter table public.wb_historic_utilization enable row level security;
drop policy if exists wb_historic_utilization_select on public.wb_historic_utilization;
create policy wb_historic_utilization_select on public.wb_historic_utilization for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_historic_utilization_insert on public.wb_historic_utilization;
create policy wb_historic_utilization_insert on public.wb_historic_utilization for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_historic_utilization_update on public.wb_historic_utilization;
create policy wb_historic_utilization_update on public.wb_historic_utilization for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_historic_utilization_delete on public.wb_historic_utilization;
create policy wb_historic_utilization_delete on public.wb_historic_utilization for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_historic_utilization from anon;
grant select, insert, update, delete on public.wb_historic_utilization to authenticated;

-- Event_History  (key: Unit_ID, Event_ID, Event_Date)
create table if not exists public.wb_event_history (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_unit_id text not null default '',
  k_event_id text not null default '',
  k_event_date text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_unit_id, k_event_id, k_event_date)
);
create index if not exists wb_event_history_order_idx on public.wb_event_history(tenant_id, row_no);
drop trigger if exists wb_event_history_updated_at on public.wb_event_history;
create trigger wb_event_history_updated_at before insert or update on public.wb_event_history
  for each row execute function public.set_updated_at();
alter table public.wb_event_history enable row level security;
drop policy if exists wb_event_history_select on public.wb_event_history;
create policy wb_event_history_select on public.wb_event_history for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_event_history_insert on public.wb_event_history;
create policy wb_event_history_insert on public.wb_event_history for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_event_history_update on public.wb_event_history;
create policy wb_event_history_update on public.wb_event_history for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_event_history_delete on public.wb_event_history;
create policy wb_event_history_delete on public.wb_event_history for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_event_history from anon;
grant select, insert, update, delete on public.wb_event_history to authenticated;

-- Derate  (key: Unit_ID, Year, Month)
create table if not exists public.wb_derate (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_unit_id text not null default '',
  k_year text not null default '',
  k_month text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_unit_id, k_year, k_month)
);
create index if not exists wb_derate_order_idx on public.wb_derate(tenant_id, row_no);
drop trigger if exists wb_derate_updated_at on public.wb_derate;
create trigger wb_derate_updated_at before insert or update on public.wb_derate
  for each row execute function public.set_updated_at();
alter table public.wb_derate enable row level security;
drop policy if exists wb_derate_select on public.wb_derate;
create policy wb_derate_select on public.wb_derate for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_derate_insert on public.wb_derate;
create policy wb_derate_insert on public.wb_derate for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_derate_update on public.wb_derate;
create policy wb_derate_update on public.wb_derate for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_derate_delete on public.wb_derate;
create policy wb_derate_delete on public.wb_derate for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_derate from anon;
grant select, insert, update, delete on public.wb_derate to authenticated;

-- Leases  (key: Lease_ID)
create table if not exists public.wb_leases (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_lease_id text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_lease_id)
);
create index if not exists wb_leases_order_idx on public.wb_leases(tenant_id, row_no);
drop trigger if exists wb_leases_updated_at on public.wb_leases;
create trigger wb_leases_updated_at before insert or update on public.wb_leases
  for each row execute function public.set_updated_at();
alter table public.wb_leases enable row level security;
drop policy if exists wb_leases_select on public.wb_leases;
create policy wb_leases_select on public.wb_leases for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_leases_insert on public.wb_leases;
create policy wb_leases_insert on public.wb_leases for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_leases_update on public.wb_leases;
create policy wb_leases_update on public.wb_leases for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_leases_delete on public.wb_leases;
create policy wb_leases_delete on public.wb_leases for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_leases from anon;
grant select, insert, update, delete on public.wb_leases to authenticated;

-- Lease_Periods  (key: Lease_ID, Period_No)
create table if not exists public.wb_lease_periods (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_lease_id text not null default '',
  k_period_no text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_lease_id, k_period_no)
);
create index if not exists wb_lease_periods_order_idx on public.wb_lease_periods(tenant_id, row_no);
drop trigger if exists wb_lease_periods_updated_at on public.wb_lease_periods;
create trigger wb_lease_periods_updated_at before insert or update on public.wb_lease_periods
  for each row execute function public.set_updated_at();
alter table public.wb_lease_periods enable row level security;
drop policy if exists wb_lease_periods_select on public.wb_lease_periods;
create policy wb_lease_periods_select on public.wb_lease_periods for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_lease_periods_insert on public.wb_lease_periods;
create policy wb_lease_periods_insert on public.wb_lease_periods for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_lease_periods_update on public.wb_lease_periods;
create policy wb_lease_periods_update on public.wb_lease_periods for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_lease_periods_delete on public.wb_lease_periods;
create policy wb_lease_periods_delete on public.wb_lease_periods for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_lease_periods from anon;
grant select, insert, update, delete on public.wb_lease_periods to authenticated;

-- Lease_Events  (key: Lease_ID, Event_ID, Unit_ID, Period_No)
create table if not exists public.wb_lease_events (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_lease_id text not null default '',
  k_event_id text not null default '',
  k_unit_id text not null default '',
  k_period_no text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_lease_id, k_event_id, k_unit_id, k_period_no)
);
create index if not exists wb_lease_events_order_idx on public.wb_lease_events(tenant_id, row_no);
drop trigger if exists wb_lease_events_updated_at on public.wb_lease_events;
create trigger wb_lease_events_updated_at before insert or update on public.wb_lease_events
  for each row execute function public.set_updated_at();
alter table public.wb_lease_events enable row level security;
drop policy if exists wb_lease_events_select on public.wb_lease_events;
create policy wb_lease_events_select on public.wb_lease_events for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_lease_events_insert on public.wb_lease_events;
create policy wb_lease_events_insert on public.wb_lease_events for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_lease_events_update on public.wb_lease_events;
create policy wb_lease_events_update on public.wb_lease_events for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_lease_events_delete on public.wb_lease_events;
create policy wb_lease_events_delete on public.wb_lease_events for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_lease_events from anon;
grant select, insert, update, delete on public.wb_lease_events to authenticated;

-- Rate_History  (key: Lease_ID, Event_ID, Unit_ID, Effective_From)
create table if not exists public.wb_rate_history (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_lease_id text not null default '',
  k_event_id text not null default '',
  k_unit_id text not null default '',
  k_effective_from text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_lease_id, k_event_id, k_unit_id, k_effective_from)
);
create index if not exists wb_rate_history_order_idx on public.wb_rate_history(tenant_id, row_no);
drop trigger if exists wb_rate_history_updated_at on public.wb_rate_history;
create trigger wb_rate_history_updated_at before insert or update on public.wb_rate_history
  for each row execute function public.set_updated_at();
alter table public.wb_rate_history enable row level security;
drop policy if exists wb_rate_history_select on public.wb_rate_history;
create policy wb_rate_history_select on public.wb_rate_history for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_rate_history_insert on public.wb_rate_history;
create policy wb_rate_history_insert on public.wb_rate_history for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_rate_history_update on public.wb_rate_history;
create policy wb_rate_history_update on public.wb_rate_history for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_rate_history_delete on public.wb_rate_history;
create policy wb_rate_history_delete on public.wb_rate_history for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_rate_history from anon;
grant select, insert, update, delete on public.wb_rate_history to authenticated;

-- Rate_Tables  (key: Rate_Table_ID, Ratio, Derate)
create table if not exists public.wb_rate_tables (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_rate_table_id text not null default '',
  k_ratio text not null default '',
  k_derate text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_rate_table_id, k_ratio, k_derate)
);
create index if not exists wb_rate_tables_order_idx on public.wb_rate_tables(tenant_id, row_no);
drop trigger if exists wb_rate_tables_updated_at on public.wb_rate_tables;
create trigger wb_rate_tables_updated_at before insert or update on public.wb_rate_tables
  for each row execute function public.set_updated_at();
alter table public.wb_rate_tables enable row level security;
drop policy if exists wb_rate_tables_select on public.wb_rate_tables;
create policy wb_rate_tables_select on public.wb_rate_tables for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_rate_tables_insert on public.wb_rate_tables;
create policy wb_rate_tables_insert on public.wb_rate_tables for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_rate_tables_update on public.wb_rate_tables;
create policy wb_rate_tables_update on public.wb_rate_tables for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_rate_tables_delete on public.wb_rate_tables;
create policy wb_rate_tables_delete on public.wb_rate_tables for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_rate_tables from anon;
grant select, insert, update, delete on public.wb_rate_tables to authenticated;

-- MR_Opening_Balances  (key: Lease_ID, Event_ID, Unit_ID, As_Of_Date)
create table if not exists public.wb_mr_opening_balances (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_lease_id text not null default '',
  k_event_id text not null default '',
  k_unit_id text not null default '',
  k_as_of_date text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_lease_id, k_event_id, k_unit_id, k_as_of_date)
);
create index if not exists wb_mr_opening_balances_order_idx on public.wb_mr_opening_balances(tenant_id, row_no);
drop trigger if exists wb_mr_opening_balances_updated_at on public.wb_mr_opening_balances;
create trigger wb_mr_opening_balances_updated_at before insert or update on public.wb_mr_opening_balances
  for each row execute function public.set_updated_at();
alter table public.wb_mr_opening_balances enable row level security;
drop policy if exists wb_mr_opening_balances_select on public.wb_mr_opening_balances;
create policy wb_mr_opening_balances_select on public.wb_mr_opening_balances for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_mr_opening_balances_insert on public.wb_mr_opening_balances;
create policy wb_mr_opening_balances_insert on public.wb_mr_opening_balances for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_mr_opening_balances_update on public.wb_mr_opening_balances;
create policy wb_mr_opening_balances_update on public.wb_mr_opening_balances for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_mr_opening_balances_delete on public.wb_mr_opening_balances;
create policy wb_mr_opening_balances_delete on public.wb_mr_opening_balances for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_mr_opening_balances from anon;
grant select, insert, update, delete on public.wb_mr_opening_balances to authenticated;

-- MR_Ledger  (key: Lease_ID, Event_ID, Unit_ID, Date, Type, Reference)
create table if not exists public.wb_mr_ledger (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_lease_id text not null default '',
  k_event_id text not null default '',
  k_unit_id text not null default '',
  k_date text not null default '',
  k_type text not null default '',
  k_reference text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_lease_id, k_event_id, k_unit_id, k_date, k_type, k_reference)
);
create index if not exists wb_mr_ledger_order_idx on public.wb_mr_ledger(tenant_id, row_no);
drop trigger if exists wb_mr_ledger_updated_at on public.wb_mr_ledger;
create trigger wb_mr_ledger_updated_at before insert or update on public.wb_mr_ledger
  for each row execute function public.set_updated_at();
alter table public.wb_mr_ledger enable row level security;
drop policy if exists wb_mr_ledger_select on public.wb_mr_ledger;
create policy wb_mr_ledger_select on public.wb_mr_ledger for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_mr_ledger_insert on public.wb_mr_ledger;
create policy wb_mr_ledger_insert on public.wb_mr_ledger for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_mr_ledger_update on public.wb_mr_ledger;
create policy wb_mr_ledger_update on public.wb_mr_ledger for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists wb_mr_ledger_delete on public.wb_mr_ledger;
create policy wb_mr_ledger_delete on public.wb_mr_ledger for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.wb_mr_ledger from anon;
grant select, insert, update, delete on public.wb_mr_ledger to authenticated;

-- Invoice_Lines  (key: Doc_ID, Invoice_No, Line_No)
create table if not exists public.invoice_lines (
  tenant_id uuid not null references public.tenants(id) on delete cascade,
  k_doc_id text not null default '',
  k_invoice_no text not null default '',
  k_line_no text not null default '',
  row_no integer not null default 0,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (tenant_id, k_doc_id, k_invoice_no, k_line_no)
);
create index if not exists invoice_lines_order_idx on public.invoice_lines(tenant_id, row_no);
drop trigger if exists invoice_lines_updated_at on public.invoice_lines;
create trigger invoice_lines_updated_at before insert or update on public.invoice_lines
  for each row execute function public.set_updated_at();
alter table public.invoice_lines enable row level security;
drop policy if exists invoice_lines_select on public.invoice_lines;
create policy invoice_lines_select on public.invoice_lines for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists invoice_lines_insert on public.invoice_lines;
create policy invoice_lines_insert on public.invoice_lines for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists invoice_lines_update on public.invoice_lines;
create policy invoice_lines_update on public.invoice_lines for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists invoice_lines_delete on public.invoice_lines;
create policy invoice_lines_delete on public.invoice_lines for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
revoke all on public.invoice_lines from anon;
grant select, insert, update, delete on public.invoice_lines to authenticated;
