"""Regenerate supabase/migrations/*_workbook_tables.sql and *_erase.sql from
src/fleet_erp/store/schema.py.  Usage: python tools/generate_store_migration.py
(after migrations are applied, write the output to NEW migration files instead)."""
import os
import sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
MIG = os.path.join(ROOT, "supabase", "migrations")
from fleet_erp.store import schema
M = "tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid())"
out = ["-- One table per Excel sheet (SCHEMA.md §5). GENERATED from src/fleet_erp/store/schema.py",
       "-- (tests/store/test_migrations.py checks they stay in sync).",
       "-- Layout: tenant_id + key columns k_<col> (text, '' = blank) = primary key; row_no = row",
       "-- order in the sheet; data = the full row {column: value} exactly as in Excel (dates as",
       '-- {"$dt": iso}); updated_at.', ""]
for sp in schema.SHEETS:
    t = f"public.{sp.table}"
    keys = ",\n".join(f"  {c} text not null default ''" for c in sp.key_columns)
    pk = ", ".join(("tenant_id",) + sp.key_columns)
    out += [f"-- {sp.name}  (key: {', '.join(sp.keys)})",
            f"create table if not exists {t} (",
            "  tenant_id uuid not null references public.tenants(id) on delete cascade,",
            keys + ",",
            "  row_no integer not null default 0,",
            "  data jsonb not null default '{}'::jsonb,",
            "  updated_at timestamptz not null default now(),",
            f"  primary key ({pk})", ");",
            f"create index if not exists {sp.table}_order_idx on {t}(tenant_id, row_no);",
            f"drop trigger if exists {sp.table}_updated_at on {t};",
            f"create trigger {sp.table}_updated_at before insert or update on {t}",
            "  for each row execute function public.set_updated_at();",
            f"alter table {t} enable row level security;"]
    for op in ("select", "insert", "update", "delete"):
        pol = f"{sp.table}_{op}"
        out.append(f"drop policy if exists {pol} on {t};")
        if op == "select" or op == "delete":
            out.append(f"create policy {pol} on {t} for {op} to authenticated\n  using ({M});")
        elif op == "insert":
            out.append(f"create policy {pol} on {t} for {op} to authenticated\n  with check ({M});")
        else:
            out.append(f"create policy {pol} on {t} for {op} to authenticated\n  using ({M})\n  with check ({M});")
    out += [f"revoke all on {t} from anon;",
            f"grant select, insert, update, delete on {t} to authenticated;", ""]
open(os.path.join(MIG, "20261207000200_workbook_tables.sql"), "w").write("\n".join(out))

tables = [f"public.{sp.table}" for sp in schema.SHEETS] + ["public.tenant_sheets", "public.documents", "public.notifications"]
dels = "\n".join(f"  delete from {t} where tenant_id = p_tenant;" for t in tables)
erase = f"""-- erase_tenant(): "Erase everything" (SCHEMA §2). Deletes every row of the tenant and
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
{dels}
  delete from public.audit_log where tenant_id = p_tenant;
  insert into public.audit_log (tenant_id, user_id, at, action, detail)
  values (p_tenant, v_uid, v_at, 'erase', 'tenant erased at ' || to_char(v_at at time zone 'UTC',
          'YYYY-MM-DD"T"HH24:MI:SS"Z"'));
  update public.tenants set last_updated_at = null, as_of_date = null where id = p_tenant;
end $$;

revoke all on function public.erase_tenant(uuid) from public, anon;
grant execute on function public.erase_tenant(uuid) to authenticated;
"""
open(os.path.join(MIG, "20261207000400_erase.sql"), "w").write(erase)
