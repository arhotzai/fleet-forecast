# Supabase migrations — Fleet Forecast data platform (track B)

**Status: NOT applied.** These files are written for the live project
`nnrgpymqfhotxmsfujms` but must only be applied after the user approves (SCHEMA.md §10).

| file | creates |
|---|---|
| `20261207000100_tenancy.sql` | `tenants`, `tenant_members`, `audit_log` (append-only), `tenant_sheets` (column order / row counts per sheet), `set_updated_at()` trigger, RLS, `create_tenant(p_name)` |
| `20261207000200_workbook_tables.sql` | one table per Excel sheet (`wb_config` … `wb_mr_ledger`, `invoice_lines`) with RLS select/insert/update/delete. **Generated** from `src/fleet_erp/store/schema.py` |
| `20261207000300_documents.sql` | `documents` (metadata + invoice workflow status; file in Storage) and `notifications`, both with RLS |
| `20261207000400_erase.sql` | `erase_tenant(p_tenant)` (owner only; leaves one audit line) |
| `20261213000100_provisions.sql` | `wb_lease_provisions`, `wb_unit_movements` (special provisions, engine / APU installations) + `erase_tenant()` covering them. Until it runs, these two read as empty and saving to them says to run it |
| `20261215000100_llp_catalog.sql` | `wb_llp_catalog`, `wb_thrust_map` (LLP catalogue, thrust map) + `erase_tenant()` covering them |
| `20261217000100_event_costs.sql` | `wb_event_costs` (shop-visit costs per unit kind / type / event) + `erase_tenant()` covering it. Until it runs, Event_Costs reads as empty and saving to it says to run it |
| `20261217000200_accounting_calendar.sql` | `wb_accounting_calendar` (month close dates), notification kinds `invoice_not_received` and `month_close_due`, `erase_tenant()` covering it. Until it runs, Accounting_Calendar reads as empty |
| `20261207000500_storage.sql` | private bucket `fleet-docs` + `storage.objects` policies on `<tenant_id>/…` |

Every tenant table: `tenant_id` in the primary key, `updated_at`, RLS on, policy
`tenant_id in (select tenant_id from tenant_members where user_id = auth.uid())`.
`tenant_members` is readable only for `user_id = auth.uid()` and written only by
`create_tenant()` (security definer). `audit_log` has no update/delete policy.
The backend uses only the caller's JWT + anon key (no service key).

## Apply (later, after approval)

Option A — Supabase CLI (preferred):

```bash
cd ~/fleet-erp
supabase login
supabase link --project-ref nnrgpymqfhotxmsfujms
supabase db push --dry-run      # review: must list exactly the 5 files above
supabase db push
```

Option B — Dashboard → SQL editor: paste and run the five files **in file-name order**
(0100 → 0500). They are idempotent (`if not exists` / `drop policy if exists`), so a
re-run is safe.

## Verify after applying

1. Table editor: every `wb_*` table, `invoice_lines`, `documents`, `tenants`,
   `tenant_members`, `audit_log`, `tenant_sheets`, `notifications` shows **RLS enabled**.
2. Storage → `fleet-docs` exists and is **private**; 4 policies on `storage.objects`.
3. Two test users A and B (SQL editor, `set local role authenticated; set local
   request.jwt.claims = '{"sub":"<uid A>"}';`): `select public.create_tenant('A');` then
   as B `select * from wb_fleet;` returns nothing of A's, and an insert with A's
   tenant_id fails with an RLS error.
4. Backend: set `FLEET_STORE=supabase` (and `SUPABASE_URL`, `SUPABASE_ANON_KEY`, already
   defaulted in api/main.py), restart, `GET /db/status` → `{"has_database": false, ...}`.

## Changing a sheet's key

Edit `SHEETS` in `src/fleet_erp/store/schema.py`, regenerate (`python tools/generate_store_migration.py`) the workbook-tables
migration as a NEW migration (never edit an applied one), and run
`pytest tests/store/test_migrations.py`.

## Rollback (destroys all saved data)

```sql
drop function if exists public.erase_tenant(uuid), public.create_tenant(text);
drop table if exists public.invoice_lines, public.documents, public.tenant_sheets,
  public.audit_log, public.tenant_members, public.tenants cascade;
-- plus every public.wb_* table (see 0200), the bucket fleet-docs and its 4 policies.
```
