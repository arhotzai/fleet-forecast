-- Documents (contracts / invoices) metadata + invoice workflow (SCHEMA §7.1) and
-- notifications (§7.2). Files live in Storage bucket fleet-docs at
-- <tenant_id>/<kind>/<doc_id>/<file>. SCHEMA.md §5.5. Invoice lines: table
-- public.invoice_lines (created with the workbook tables, migration 0200).

create table if not exists public.documents (
  tenant_id          uuid not null references public.tenants(id) on delete cascade,
  doc_id             uuid not null default gen_random_uuid(),
  kind               text not null check (kind in ('Contract', 'Invoice', 'Statement', 'Other')),
  file_path          text not null,
  file_name          text not null,
  content_type       text,
  size_bytes         bigint,
  lease_id           text,
  asset_id           text,
  year               integer,
  month              integer check (month between 1 and 12),
  uploaded_at        timestamptz not null default now(),
  uploaded_by        uuid default auth.uid(),
  extraction_status  text not null default 'none'
                     check (extraction_status in ('none', 'extracted', 'failed', 'reviewed')),
  notes              text,
  -- invoice workflow: uploaded → read → pending_approval → approved | approved_with_difference | rejected
  status             text not null default 'uploaded'
                     check (status in ('uploaded', 'read', 'pending_approval', 'approved',
                                       'approved_with_difference', 'rejected')),
  invoice_no         text,
  invoice_date       date,
  lessor             text,
  currency           text,
  total_amount       numeric,
  approved_by        uuid,
  approved_at        timestamptz,
  reject_reason      text,
  updated_at         timestamptz not null default now(),
  primary key (tenant_id, doc_id),
  -- the file must sit in the tenant's own folder
  constraint documents_path_in_tenant check (split_part(file_path, '/', 1) = tenant_id::text)
);
create index if not exists documents_period_idx on public.documents(tenant_id, year, month);

drop trigger if exists documents_updated_at on public.documents;
create trigger documents_updated_at before insert or update on public.documents
  for each row execute function public.set_updated_at();

alter table public.documents enable row level security;
drop policy if exists documents_select on public.documents;
create policy documents_select on public.documents for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists documents_insert on public.documents;
create policy documents_insert on public.documents for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists documents_update on public.documents;
create policy documents_update on public.documents for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists documents_delete on public.documents;
create policy documents_delete on public.documents for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));

revoke all on public.documents from anon;
grant select, insert, update, delete on public.documents to authenticated;

-- ── notifications (§7.2) ─────────────────────────────────────────────────────
-- id is text: stored computed reminders keep a stable id (kind:lease:asset:due_date);
-- invoice notifications use invoice_pending_approval:<doc_id> / invoice_difference:<doc_id>.
create table if not exists public.notifications (
  tenant_id     uuid not null references public.tenants(id) on delete cascade,
  id            text not null,
  kind          text not null check (kind in ('off_lease_gap', 'escalation_due', 'adjustment_due',
                  'redelivery_due', 'period_ending', 'invoice_pending_approval',
                  'invoice_difference', 'consistency_error')),
  severity      text not null default 'info' check (severity in ('error', 'warning', 'info')),
  lease_id      text,
  asset_id      text,
  due_date      date,
  title         text not null,
  message       text,
  doc_id        uuid,
  created_at    timestamptz not null default now(),
  read_at       timestamptz,
  dismissed_at  timestamptz,
  updated_at    timestamptz not null default now(),
  primary key (tenant_id, id)
);
drop trigger if exists notifications_updated_at on public.notifications;
create trigger notifications_updated_at before insert or update on public.notifications
  for each row execute function public.set_updated_at();

alter table public.notifications enable row level security;
drop policy if exists notifications_select on public.notifications;
create policy notifications_select on public.notifications for select to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists notifications_insert on public.notifications;
create policy notifications_insert on public.notifications for insert to authenticated
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists notifications_update on public.notifications;
create policy notifications_update on public.notifications for update to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()))
  with check (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));
drop policy if exists notifications_delete on public.notifications;
create policy notifications_delete on public.notifications for delete to authenticated
  using (tenant_id in (select tenant_id from public.tenant_members where user_id = auth.uid()));

revoke all on public.notifications from anon;
grant select, insert, update, delete on public.notifications to authenticated;
