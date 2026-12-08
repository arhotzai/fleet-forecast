-- Private Storage bucket for documents: fleet-docs, path <tenant_id>/<kind>/<doc_id>/<file>.
-- Access only to objects whose first folder is one of the caller's tenant ids.

insert into storage.buckets (id, name, public)
values ('fleet-docs', 'fleet-docs', false)
on conflict (id) do update set public = false;

drop policy if exists "fleet-docs select own tenant" on storage.objects;
create policy "fleet-docs select own tenant" on storage.objects for select to authenticated
  using (bucket_id = 'fleet-docs' and (storage.foldername(name))[1] in
         (select tenant_id::text from public.tenant_members where user_id = auth.uid()));

drop policy if exists "fleet-docs insert own tenant" on storage.objects;
create policy "fleet-docs insert own tenant" on storage.objects for insert to authenticated
  with check (bucket_id = 'fleet-docs' and (storage.foldername(name))[1] in
              (select tenant_id::text from public.tenant_members where user_id = auth.uid()));

drop policy if exists "fleet-docs update own tenant" on storage.objects;
create policy "fleet-docs update own tenant" on storage.objects for update to authenticated
  using (bucket_id = 'fleet-docs' and (storage.foldername(name))[1] in
         (select tenant_id::text from public.tenant_members where user_id = auth.uid()))
  with check (bucket_id = 'fleet-docs' and (storage.foldername(name))[1] in
              (select tenant_id::text from public.tenant_members where user_id = auth.uid()));

drop policy if exists "fleet-docs delete own tenant" on storage.objects;
create policy "fleet-docs delete own tenant" on storage.objects for delete to authenticated
  using (bucket_id = 'fleet-docs' and (storage.foldername(name))[1] in
         (select tenant_id::text from public.tenant_members where user_id = auth.uid()));
