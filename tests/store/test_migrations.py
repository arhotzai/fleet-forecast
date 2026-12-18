"""The SQL migrations match the store registry and secure every table."""
import glob
import os
import re

from fleet_erp.store import schema

MIG = os.path.join(os.path.dirname(__file__), "..", "..", "supabase", "migrations")
SQL = "\n".join(open(f).read() for f in sorted(glob.glob(os.path.join(MIG, "*.sql"))))
RULE = "tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid())"


def _create(table):
    m = re.search(rf"create table if not exists public\.{table} \((.*?)\n\);", SQL, re.S)
    assert m, f"no create table for {table}"
    return m.group(1)


def test_every_sheet_has_a_table_with_tenant_key_and_rls():
    for sp in schema.SHEETS:
        body = _create(sp.table)
        pk = ", ".join(("tenant_id",) + sp.key_columns)
        assert f"primary key ({pk})" in body, sp.name
        assert "updated_at" in body and "data jsonb" in body
        assert f"alter table public.{sp.table} enable row level security;" in SQL
        for op in ("select", "insert", "update", "delete"):
            assert re.search(rf"create policy {sp.table}_{op} on public\.{sp.table} for {op} to authenticated"
                             rf"\s+(using|with check) \({re.escape(RULE)}\)", SQL), (sp.name, op)
        assert f"delete from public.{sp.table} where tenant_id = p_tenant;" in SQL      # erase covers it


def test_workspace_tables_rls_and_functions():
    for t in ("tenants", "tenant_members", "audit_log", "tenant_sheets", "documents", "notifications"):
        _create(t)
        assert re.search(rf"alter table public\.{t}\s+enable row level security;", SQL), t
    assert "create policy tenant_members_select on public.tenant_members for select to authenticated\n" \
           "  using (user_id = auth.uid());" in SQL
    assert not re.search(r"create policy \w+ on public\.audit_log for (update|delete)", SQL)   # append-only
    for fn in ("create_tenant(p_name text", "erase_tenant(p_tenant uuid)"):
        m = re.search(rf"create or replace function public\.{re.escape(fn)}.*?\$\$;", SQL, re.S)
        assert m and "security definer" in m.group(0) and "auth.uid()" in m.group(0), fn
    assert "grant execute on function public.erase_tenant(uuid) to authenticated;" in SQL
    assert "service_role" not in SQL


def test_storage_bucket_private_with_tenant_prefix_policies():
    assert "values ('fleet-docs', 'fleet-docs', false)" in SQL
    for op in ("select", "insert", "update", "delete"):
        m = re.search(rf'create policy "fleet-docs {op} own tenant" on storage\.objects for {op}.*?;', SQL, re.S)
        assert m and "(storage.foldername(name))[1] in" in m.group(0) and "auth.uid()" in m.group(0), op


def test_documents_and_notifications_columns():
    doc = _create("documents")
    for c in ("status", "invoice_no", "invoice_date", "lessor", "currency", "total_amount", "approved_by",
              "approved_at", "reject_reason", "'approved_with_difference'"):
        assert c in doc, c
    notif = _create("notifications")
    # kinds added later widen the check constraint in their own migration
    later = "\n".join(re.findall(r"add constraint notifications_kind_check\s+check \(kind in \((.*?)\)\);", SQL, re.S))
    for c in schema.NOTIFICATION_KINDS:
        assert f"'{c}'" in notif or f"'{c}'" in later, c
