"""
SupabaseStore — the real database: PostgREST + Storage over HTTPS, authenticated with
the CALLER'S OWN access token (Authorization: Bearer <user JWT>) and the public anon
key, exactly like api/main.py's auth check. No service key: Postgres RLS and the
Storage policies (supabase/migrations) are what keep one tenant out of another's data.
"""
from __future__ import annotations

import os
from urllib.parse import quote

import httpx

from fleet_erp.store import schema
from fleet_erp.store.base import (NOTIF_COLS, Conflict, Forbidden, NotFound, Principal, Store, StoreError)

BUCKET = "fleet-docs"
_PAGE = 1000          # PostgREST default max-rows
_BATCH = 500
_DOC_COLS = ("doc_id", "kind", "file_path", "file_name", "content_type", "size_bytes", "lease_id",
             "asset_id", "year", "month", "uploaded_at", "uploaded_by", "extraction_status", "notes",
             "status", "invoice_no", "invoice_date", "lessor", "currency", "total_amount", "approved_by", "approved_at", "reject_reason")


class SupabaseStore(Store):
    backend = "supabase"

    def __init__(self, url: str | None = None, anon_key: str | None = None,
                 transport: httpx.BaseTransport | None = None, timeout: float = 60):
        super().__init__()
        self.url = (url or os.environ.get("SUPABASE_URL")
                    or "https://nnrgpymqfhotxmsfujms.supabase.co").rstrip("/")
        self.anon_key = anon_key or os.environ.get("SUPABASE_ANON_KEY") or \
            "sb_publishable_EGefI_TNzU9x_TSqVo8Q5Q_om1V3pvG"
        self._http = httpx.Client(transport=transport, timeout=timeout)

    # ---------- plumbing ----------
    def _headers(self, ctx: Principal, extra: dict | None = None) -> dict:
        if not ctx or not ctx.token:
            raise Forbidden("No access token: the database needs a signed-in user.")
        h = {"Authorization": f"Bearer {ctx.token}", "apikey": self.anon_key}
        if extra:
            h.update(extra)
        return h

    @staticmethod
    def _raise(r: httpx.Response, what: str):
        if r.status_code < 300:
            return
        try:
            body = r.json()
            msg = body.get("message") or body.get("error") or r.text
        except Exception:
            msg = r.text
        msg = f"{what}: {msg}"
        if r.status_code in (401, 403):
            raise Forbidden(msg)
        if r.status_code == 404:
            raise NotFound(msg)
        if r.status_code == 409:
            raise Conflict(msg)
        err = StoreError(msg)
        err.status = 502
        raise err

    def _rest(self, ctx, method, table, params=None, json=None, prefer=None, what=""):
        extra = {"Prefer": prefer} if prefer else None
        r = self._http.request(method, f"{self.url}/rest/v1/{table}", params=params, json=json,
                               headers=self._headers(ctx, extra))
        self._raise(r, what or f"{method} {table}")
        if r.status_code == 204 or not r.content:
            return None
        return r.json()

    def _rpc(self, ctx, fn, args):
        return self._rest(ctx, "POST", f"rpc/{fn}", json=args, what=f"rpc {fn}")

    @staticmethod
    def _key_params(sp: schema.SheetSpec, key) -> dict:
        return {c: f"eq.{v}" for c, v in zip(sp.key_columns, key)}

    # ---------- tenants ----------
    def tenant(self, ctx):
        mem = self._rest(ctx, "GET", "tenant_members",
                         {"select": "tenant_id", "user_id": f"eq.{ctx.user_id}"}) or []
        if not mem:
            return None
        rows = self._rest(ctx, "GET", "tenants", {"select": "*", "id": f"eq.{mem[0]['tenant_id']}"}) or []
        if not rows:
            return None
        t = rows[0]
        return {"id": t["id"], "name": t.get("name"), "created_at": t.get("created_at"),
                "last_updated_at": t.get("last_updated_at"), "as_of_date": t.get("as_of_date")}

    def _create_tenant(self, ctx, name):
        self._rpc(ctx, "create_tenant", {"p_name": name})
        t = self.tenant(ctx)
        if t is None:
            raise StoreError("Could not create the workspace.")
        return t

    def _update_tenant(self, ctx, tid, fields):
        body = {k: v for k, v in fields.items() if k in ("name", "last_updated_at", "as_of_date")}
        if "as_of_date" in body and body["as_of_date"]:
            import pandas as pd
            ts = pd.to_datetime(body["as_of_date"], errors="coerce")
            body["as_of_date"] = None if pd.isna(ts) else ts.strftime("%Y-%m-%d")
        self._rest(ctx, "PATCH", "tenants", {"id": f"eq.{tid}"}, json=body, prefer="return=minimal")

    # ---------- sheets ----------
    def _sheet_meta(self, ctx, tid):
        rows = self._rest(ctx, "GET", "tenant_sheets",
                          {"select": "sheet,position,columns,row_count", "tenant_id": f"eq.{tid}"}) or []
        return {r["sheet"]: {"position": r["position"], "columns": list(r["columns"] or []),
                             "row_count": r["row_count"]} for r in rows}

    def _put_sheet_meta(self, ctx, tid, sheet, position, columns, row_count):
        self._rest(ctx, "POST", "tenant_sheets", {"on_conflict": "tenant_id,sheet"},
                   json=[{"tenant_id": tid, "sheet": sheet, "position": position,
                          "columns": columns, "row_count": row_count}],
                   prefer="resolution=merge-duplicates,return=minimal")

    def _fetch_rows(self, ctx, tid, sheet):
        try:
            return self._fetch_rows_raw(ctx, tid, sheet)
        except (NotFound, StoreError) as e:
            # a table added after the database was set up (schema.LATER_TABLES) reads as empty
            # until its migration is run — the rest of the database keeps working
            if sheet in schema.LATER_TABLES and _missing_table(e):
                return []
            raise

    def _fetch_rows_raw(self, ctx, tid, sheet):
        sp = schema.BY_NAME[sheet]
        out, offset = [], 0
        cols = ",".join(sp.key_columns)
        while True:
            page = self._rest(ctx, "GET", sp.table, {
                "select": f"{cols},row_no,data", "tenant_id": f"eq.{tid}",
                "order": "row_no.asc," + ",".join(f"{c}.asc" for c in sp.key_columns),
                "limit": str(_PAGE), "offset": str(offset)}) or []
            out += [{"key": tuple(r[c] for c in sp.key_columns), "row_no": r["row_no"],
                     "data": r["data"] or {}} for r in page]
            if len(page) < _PAGE:
                return out
            offset += _PAGE

    def _upsert_rows(self, ctx, tid, sheet, rows):
        sp = schema.BY_NAME[sheet]
        conflict = ",".join(("tenant_id",) + sp.key_columns)
        for i in range(0, len(rows), _BATCH):
            body = [{"tenant_id": tid, **dict(zip(sp.key_columns, r["key"])),
                     "row_no": r["row_no"], "data": r["data"]} for r in rows[i:i + _BATCH]]
            try:
                self._rest(ctx, "POST", sp.table, {"on_conflict": conflict}, json=body,
                           prefer="resolution=merge-duplicates,return=minimal", what=f"save {sheet}")
            except (NotFound, StoreError) as e:
                if sheet in schema.LATER_TABLES and _missing_table(e):
                    raise StoreError(f"{sheet} needs a one-time database update: run "
                                     f"{schema.LATER_TABLES[sheet]} in the Supabase SQL editor.") from e
                raise

    def _delete_rows(self, ctx, tid, sheet, keys):
        sp = schema.BY_NAME[sheet]
        for k in keys:
            self._rest(ctx, "DELETE", sp.table, {"tenant_id": f"eq.{tid}", **self._key_params(sp, k)},
                       prefer="return=minimal", what=f"delete {sheet}")

    # ---------- audit / erase ----------
    def _audit(self, ctx, tid, action, detail):
        self._rest(ctx, "POST", "audit_log", json=[{"tenant_id": tid, "action": action,
                                                     "detail": detail}], prefer="return=minimal")

    def audit_log(self, ctx):
        t = self.tenant(ctx)
        if not t:
            return []
        return self._rest(ctx, "GET", "audit_log", {"select": "*", "tenant_id": f"eq.{t['id']}",
                                                     "order": "id.asc"}) or []

    def _erase_rows(self, ctx, tid):
        self._rpc(ctx, "erase_tenant", {"p_tenant": tid})

    # ---------- documents ----------
    def _doc_insert(self, ctx, tid, doc):
        body = {k: doc.get(k) for k in _DOC_COLS if k != "uploaded_by"}
        self._rest(ctx, "POST", "documents", json=[{"tenant_id": tid, **body}], prefer="return=minimal")

    def _doc_update(self, ctx, tid, doc_id, fields):
        body = {k: v for k, v in fields.items()
                if k in _DOC_COLS and k not in ("doc_id", "file_path", "uploaded_by")}
        if body:
            self._rest(ctx, "PATCH", "documents", {"tenant_id": f"eq.{tid}", "doc_id": f"eq.{doc_id}"},
                       json=body, prefer="return=minimal")

    def _doc_get(self, ctx, tid, doc_id):
        import uuid as _uuid
        try:
            _uuid.UUID(str(doc_id))
        except ValueError:
            return None
        rows = self._rest(ctx, "GET", "documents", {"select": ",".join(_DOC_COLS),
                                                     "tenant_id": f"eq.{tid}", "doc_id": f"eq.{doc_id}"}) or []
        return rows[0] if rows else None

    def _doc_list(self, ctx, tid):
        return self._rest(ctx, "GET", "documents", {"select": ",".join(_DOC_COLS),
                                                     "tenant_id": f"eq.{tid}",
                                                     "order": "uploaded_at.asc"}) or []

    def _doc_delete(self, ctx, tid, doc_id):
        self._rest(ctx, "DELETE", "documents", {"tenant_id": f"eq.{tid}", "doc_id": f"eq.{doc_id}"},
                   prefer="return=minimal")

    # ---------- notifications ----------
    def _notif_list(self, ctx, tid):
        return self._rest(ctx, "GET", "notifications", {"select": ",".join(NOTIF_COLS),
                                                         "tenant_id": f"eq.{tid}",
                                                         "order": "created_at.asc"}) or []

    def _notif_upsert(self, ctx, tid, n):
        body = {k: v for k, v in n.items() if k in NOTIF_COLS and v is not None}
        self._rest(ctx, "POST", "notifications", {"on_conflict": "tenant_id,id"},
                   json=[{"tenant_id": tid, **body}], prefer="resolution=merge-duplicates,return=minimal")

    def _notif_update(self, ctx, tid, nid, fields):
        body = {k: v for k, v in fields.items() if k in NOTIF_COLS and k != "id"}
        if body:
            self._rest(ctx, "PATCH", "notifications", {"tenant_id": f"eq.{tid}", "id": f"eq.{nid}"},
                       json=body, prefer="return=minimal")

    # ---------- Storage (bucket fleet-docs, path <tenant_id>/...) ----------
    def _obj_url(self, path: str) -> str:
        return f"{self.url}/storage/v1/object/{BUCKET}/{quote(path)}"

    def _file_put(self, ctx, path, data, content_type):
        r = self._http.post(self._obj_url(path), content=data, headers=self._headers(
            ctx, {"Content-Type": content_type or "application/octet-stream", "x-upsert": "true"}))
        self._raise(r, "upload document")

    def _file_get(self, ctx, path):
        r = self._http.get(self._obj_url(path), headers=self._headers(ctx))
        if r.status_code in (400, 404):       # Storage answers 400 'not found' for hidden objects
            return None
        self._raise(r, "download document")
        return r.content

    def _file_delete(self, ctx, paths):
        if not paths:
            return
        r = self._http.request("DELETE", f"{self.url}/storage/v1/object/{BUCKET}",
                               json={"prefixes": list(paths)}, headers=self._headers(ctx))
        self._raise(r, "delete document file")


def _missing_table(e: Exception) -> bool:
    m = str(e).lower()
    return "could not find the table" in m or "does not exist" in m or "pgrst205" in m or "42p01" in m
