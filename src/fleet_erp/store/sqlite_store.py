"""
SQLiteStore — local stand-in for the Supabase database (dev + tests).

Same tables in spirit as supabase/migrations (one generic row table instead of one
table per sheet). There is no Postgres RLS here, so the repository itself enforces
tenant scoping: every primitive checks that the caller is a member of the tenant it
touches (and every file path must start with one of the caller's tenant ids), exactly
what the RLS / Storage policies do in Supabase.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import sqlite3
import threading
import uuid

from fleet_erp.store.base import NOTIF_COLS, Forbidden, Principal, Store

_DDL = """
create table if not exists tenants (
  id text primary key, name text not null, created_at text not null,
  last_updated_at text, as_of_date text);
create table if not exists tenant_members (
  tenant_id text not null references tenants(id) on delete cascade,
  user_id text not null, role text not null default 'owner',
  primary key (tenant_id, user_id));
create table if not exists audit_log (
  id integer primary key autoincrement, tenant_id text not null, user_id text,
  at text not null, action text not null, detail text);
create table if not exists tenant_sheets (
  tenant_id text not null, sheet text not null, position integer not null,
  columns text not null, row_count integer not null default 0, updated_at text not null,
  primary key (tenant_id, sheet));
create table if not exists sheet_rows (
  tenant_id text not null, sheet text not null, key text not null, row_no integer not null,
  data text not null, updated_at text not null,
  primary key (tenant_id, sheet, key));
create table if not exists documents (
  tenant_id text not null, doc_id text not null, kind text not null, file_path text not null,
  file_name text not null, content_type text, size_bytes integer, lease_id text, asset_id text,
  year integer, month integer, uploaded_at text not null, uploaded_by text,
  extraction_status text not null default 'none', notes text, status text not null default 'uploaded',
  invoice_no text, invoice_date text, lessor text, currency text, total_amount real,
  approved_by text, approved_at text, reject_reason text, updated_at text not null,
  primary key (tenant_id, doc_id));
create table if not exists notifications (
  tenant_id text not null, id text not null, kind text not null, severity text not null,
  lease_id text, asset_id text, due_date text, title text not null, message text, doc_id text,
  created_at text not null, read_at text, dismissed_at text, updated_at text not null,
  primary key (tenant_id, id));
create table if not exists files (
  path text primary key, tenant_id text not null, content_type text, data blob not null);
"""
_DOC_COLS = ("doc_id", "kind", "file_path", "file_name", "content_type", "size_bytes", "lease_id",
             "asset_id", "year", "month", "uploaded_at", "uploaded_by", "extraction_status", "notes",
             "status", "invoice_no", "invoice_date", "lessor", "currency", "total_amount", "approved_by", "approved_at", "reject_reason")


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


class SQLiteStore(Store):
    backend = "sqlite"

    def __init__(self, path: str = ":memory:"):
        super().__init__()
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.path = path
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("pragma foreign_keys = on")
        self._lock = threading.RLock()
        with self._lock:
            self._db.executescript(_DDL)

    # ---------- plumbing ----------
    def _q(self, sql, args=()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def _x(self, sql, args=()) -> None:
        with self._lock, self._db:
            self._db.execute(sql, args)

    def _xm(self, sql, seq) -> None:
        with self._lock, self._db:
            self._db.executemany(sql, seq)

    def _member_tenants(self, ctx: Principal) -> set[str]:
        return {r["tenant_id"] for r in self._q(
            "select tenant_id from tenant_members where user_id = ?", (str(ctx.user_id),))}

    def _check(self, ctx: Principal, tid: str) -> None:
        """The RLS rule: tenant_id in (select tenant_id from tenant_members where user_id = me)."""
        if not ctx or not ctx.user_id or tid not in self._member_tenants(ctx):
            raise Forbidden("Not a member of this workspace.")

    def _check_path(self, ctx: Principal, path: str) -> str:
        tid = str(path).split("/", 1)[0]
        self._check(ctx, tid)
        return tid

    # ---------- tenants ----------
    def tenant(self, ctx):
        rows = self._q("select t.* from tenants t join tenant_members m on m.tenant_id = t.id "
                       "where m.user_id = ? order by t.created_at limit 1", (str(ctx.user_id),))
        return dict(rows[0]) if rows else None

    def _create_tenant(self, ctx, name):
        t = self.tenant(ctx)
        if t:
            return t
        tid = str(uuid.uuid4())
        with self._lock, self._db:
            self._db.execute("insert into tenants (id, name, created_at) values (?, ?, ?)",
                             (tid, name, _now()))
            self._db.execute("insert into tenant_members (tenant_id, user_id, role) values (?, ?, 'owner')",
                             (tid, str(ctx.user_id)))
            self._db.execute("insert into audit_log (tenant_id, user_id, at, action, detail) "
                             "values (?, ?, ?, 'tenant_created', ?)", (tid, str(ctx.user_id), _now(), name))
        return self.tenant(ctx)

    def _update_tenant(self, ctx, tid, fields):
        self._check(ctx, tid)
        allowed = {k: v for k, v in fields.items() if k in ("name", "last_updated_at", "as_of_date")}
        if allowed:
            sets = ", ".join(f"{k} = ?" for k in allowed)
            self._x(f"update tenants set {sets} where id = ?", (*allowed.values(), tid))

    # ---------- sheets ----------
    def _sheet_meta(self, ctx, tid):
        self._check(ctx, tid)
        return {r["sheet"]: {"position": r["position"], "columns": json.loads(r["columns"]),
                             "row_count": r["row_count"]}
                for r in self._q("select * from tenant_sheets where tenant_id = ?", (tid,))}

    def _put_sheet_meta(self, ctx, tid, sheet, position, columns, row_count):
        self._check(ctx, tid)
        self._x("insert into tenant_sheets (tenant_id, sheet, position, columns, row_count, updated_at) "
                "values (?, ?, ?, ?, ?, ?) on conflict (tenant_id, sheet) do update set "
                "position = excluded.position, columns = excluded.columns, "
                "row_count = excluded.row_count, updated_at = excluded.updated_at",
                (tid, sheet, position, json.dumps(columns), row_count, _now()))

    def _fetch_rows(self, ctx, tid, sheet):
        self._check(ctx, tid)
        return [{"key": tuple(json.loads(r["key"])), "row_no": r["row_no"], "data": json.loads(r["data"])}
                for r in self._q("select key, row_no, data from sheet_rows where tenant_id = ? and "
                                 "sheet = ? order by row_no", (tid, sheet))]

    def _upsert_rows(self, ctx, tid, sheet, rows):
        self._check(ctx, tid)
        now = _now()
        self._xm("insert into sheet_rows (tenant_id, sheet, key, row_no, data, updated_at) "
                 "values (?, ?, ?, ?, ?, ?) on conflict (tenant_id, sheet, key) do update set "
                 "row_no = excluded.row_no, data = excluded.data, updated_at = excluded.updated_at",
                 [(tid, sheet, json.dumps(list(r["key"])), r["row_no"],
                   json.dumps(r["data"], allow_nan=False), now) for r in rows])

    def _delete_rows(self, ctx, tid, sheet, keys):
        self._check(ctx, tid)
        self._xm("delete from sheet_rows where tenant_id = ? and sheet = ? and key = ?",
                 [(tid, sheet, json.dumps(list(k))) for k in keys])

    # ---------- audit / erase ----------
    def _audit(self, ctx, tid, action, detail):
        self._check(ctx, tid)
        self._x("insert into audit_log (tenant_id, user_id, at, action, detail) values (?, ?, ?, ?, ?)",
                (tid, str(ctx.user_id), _now(), action, detail))

    def audit_log(self, ctx):
        t = self.tenant(ctx)
        if not t:
            return []
        self._check(ctx, t["id"])
        return [dict(r) for r in self._q("select * from audit_log where tenant_id = ? order by id",
                                         (t["id"],))]

    def _erase_rows(self, ctx, tid):
        self._check(ctx, tid)
        at = _now()
        with self._lock, self._db:
            for tbl in ("sheet_rows", "tenant_sheets", "documents", "notifications", "audit_log", "files"):
                self._db.execute(f"delete from {tbl} where tenant_id = ?", (tid,))
            self._db.execute("insert into audit_log (tenant_id, user_id, at, action, detail) "
                             "values (?, ?, ?, 'erase', ?)", (tid, str(ctx.user_id), at,
                                                             f"tenant erased at {at}"))
            self._db.execute("update tenants set last_updated_at = null, as_of_date = null "
                             "where id = ?", (tid,))

    # ---------- documents ----------
    def _doc_insert(self, ctx, tid, doc):
        self._check(ctx, tid)
        d = {**{c: None for c in _DOC_COLS}, **doc, "uploaded_by": str(ctx.user_id)}
        self._x(f"insert into documents (tenant_id, {', '.join(_DOC_COLS)}, updated_at) values "
                f"(?, {', '.join('?' for _ in _DOC_COLS)}, ?)",
                (tid, *[d[c] for c in _DOC_COLS], _now()))

    def _doc_update(self, ctx, tid, doc_id, fields):
        self._check(ctx, tid)
        allowed = {k: v for k, v in fields.items()
                   if k in _DOC_COLS and k not in ("doc_id", "file_path", "uploaded_by")}
        if allowed:
            sets = ", ".join(f"{k} = ?" for k in allowed)
            self._x(f"update documents set {sets}, updated_at = ? where tenant_id = ? and doc_id = ?",
                    (*allowed.values(), _now(), tid, doc_id))

    def _doc_get(self, ctx, tid, doc_id):
        self._check(ctx, tid)
        rows = self._q("select * from documents where tenant_id = ? and doc_id = ?", (tid, doc_id))
        return {c: rows[0][c] for c in _DOC_COLS} if rows else None

    def _doc_list(self, ctx, tid):
        self._check(ctx, tid)
        return [{c: r[c] for c in _DOC_COLS}
                for r in self._q("select * from documents where tenant_id = ? order by uploaded_at",
                                 (tid,))]

    def _doc_delete(self, ctx, tid, doc_id):
        self._check(ctx, tid)
        self._x("delete from documents where tenant_id = ? and doc_id = ?", (tid, doc_id))

    # ---------- notifications ----------
    def _notif_list(self, ctx, tid):
        self._check(ctx, tid)
        return [{c: r[c] for c in NOTIF_COLS}
                for r in self._q("select * from notifications where tenant_id = ? order by created_at", (tid,))]

    def _notif_upsert(self, ctx, tid, n):
        self._check(ctx, tid)
        n = {**{c: None for c in NOTIF_COLS}, **n}
        n["created_at"] = n["created_at"] or _now()
        self._x(f"insert into notifications (tenant_id, {', '.join(NOTIF_COLS)}, updated_at) values "
                f"(?, {', '.join('?' for _ in NOTIF_COLS)}, ?) on conflict (tenant_id, id) do update set "
                + ", ".join(f"{c} = excluded.{c}" for c in NOTIF_COLS if c not in ("id", "created_at"))
                + ", updated_at = excluded.updated_at", (tid, *[n[c] for c in NOTIF_COLS], _now()))

    def _notif_update(self, ctx, tid, nid, fields):
        self._check(ctx, tid)
        allowed = {k: v for k, v in fields.items() if k in NOTIF_COLS and k != "id"}
        if allowed:
            sets = ", ".join(f"{k} = ?" for k in allowed)
            self._x(f"update notifications set {sets}, updated_at = ? where tenant_id = ? and id = ?",
                    (*allowed.values(), _now(), tid, nid))

    # ---------- files (the 'fleet-docs' bucket) ----------
    def _file_put(self, ctx, path, data, content_type):
        tid = self._check_path(ctx, path)
        self._x("insert into files (path, tenant_id, content_type, data) values (?, ?, ?, ?) "
                "on conflict (path) do update set data = excluded.data, "
                "content_type = excluded.content_type", (path, tid, content_type, data))

    def _file_get(self, ctx, path):
        self._check_path(ctx, path)
        rows = self._q("select data from files where path = ?", (path,))
        return bytes(rows[0]["data"]) if rows else None

    def _file_delete(self, ctx, paths):
        for p in paths:
            self._check_path(ctx, p)
        self._xm("delete from files where path = ?", [(p,) for p in paths])
