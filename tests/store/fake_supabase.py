"""In-memory stand-in for Supabase PostgREST + Storage (httpx.MockTransport).

Emulates exactly what the migrations enforce: RLS (rows visible / writable only when
tenant_id is one of the caller's tenants; tenant_members only own rows; audit_log
append-only; tenants/tenant_members written only by create_tenant), the two RPCs and
the fleet-docs Storage policies. Tokens map to user ids; unknown token → 401.
"""
from __future__ import annotations

import datetime as dt
import json
import uuid
from urllib.parse import unquote

import httpx

from fleet_erp.store import schema

ANON = "anon-test-key"


def _pk(table):
    if table == "tenants":
        return ("id",)
    if table == "tenant_members":
        return ("tenant_id", "user_id")
    if table == "tenant_sheets":
        return ("tenant_id", "sheet")
    if table == "documents":
        return ("tenant_id", "doc_id")
    if table == "audit_log":
        return ("id",)
    if table == "notifications":
        return ("tenant_id", "id")
    for sp in schema.SHEETS:
        if sp.table == table:
            return ("tenant_id",) + sp.key_columns
    return None


def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


class FakeSupabase:
    def __init__(self):
        self.tokens: dict[str, str] = {}
        self.tables: dict[str, list[dict]] = {}
        self.objects: dict[str, tuple[bytes, str]] = {}
        self._seq = 0
        self.requests = 0

    def add_user(self, token: str, uid: str):
        self.tokens[token] = uid

    def transport(self):
        return httpx.MockTransport(self.handle)

    # ---------- RLS ----------
    def members(self, uid):
        return {r["tenant_id"] for r in self.tables.get("tenant_members", []) if r["user_id"] == uid}

    def visible(self, table, row, uid):
        if table == "tenants":
            return row["id"] in self.members(uid)
        if table == "tenant_members":
            return row["user_id"] == uid
        return row.get("tenant_id") in self.members(uid)

    @staticmethod
    def _err(code, msg):
        return httpx.Response(code, json={"message": msg})

    # ---------- dispatcher ----------
    def handle(self, req: httpx.Request) -> httpx.Response:
        self.requests += 1
        if req.headers.get("apikey") != ANON:
            return self._err(401, "bad apikey")
        auth = req.headers.get("authorization", "")
        uid = self.tokens.get(auth[7:]) if auth.startswith("Bearer ") else None
        if uid is None:
            return self._err(401, "invalid JWT")
        path = req.url.path
        if path.startswith("/rest/v1/rpc/"):
            return self.rpc(path.rsplit("/", 1)[1], json.loads(req.content or b"{}"), uid)
        if path.startswith("/rest/v1/"):
            return self.rest(req, path[len("/rest/v1/"):], uid)
        if path.startswith("/storage/v1/object/"):
            return self.storage(req, path[len("/storage/v1/object/"):], uid)
        return self._err(404, "not found")

    # ---------- PostgREST ----------
    def _filters(self, req):
        out = {}
        for k, v in req.url.params.multi_items():
            if k in ("select", "order", "limit", "offset", "on_conflict"):
                continue
            assert v.startswith("eq."), f"unsupported filter {k}={v}"
            out[k] = v[3:]
        return out

    @staticmethod
    def _match(row, flt):
        return all(("" if row.get(k) is None else str(row.get(k))) == v for k, v in flt.items())

    def rest(self, req, table, uid):
        rows = self.tables.setdefault(table, [])
        flt = self._filters(req)
        m = req.method
        if m == "GET":
            sel = [r for r in rows if self.visible(table, r, uid) and self._match(r, flt)]
            order = req.url.params.get("order")
            if order:
                for part in reversed(order.split(",")):
                    col, _, d = part.partition(".")
                    sel.sort(key=lambda r: (r.get(col) is None, r.get(col)), reverse=(d == "desc"))
            off = int(req.url.params.get("offset", 0))
            lim = req.url.params.get("limit")
            sel = sel[off: off + int(lim) if lim else None]
            cols = req.url.params.get("select", "*")
            if cols != "*":
                sel = [{c: r.get(c) for c in cols.split(",")} for r in sel]
            return httpx.Response(200, json=json.loads(json.dumps(sel)))
        if m == "POST":
            body = json.loads(req.content)
            body = body if isinstance(body, list) else [body]
            if table in ("tenants", "tenant_members"):
                return self._err(403, "new row violates row-level security policy")
            upsert = "merge-duplicates" in req.headers.get("prefer", "")
            pk = _pk(table)
            idx = {tuple(str(r.get(c)) for c in pk): r for r in rows}
            for b in body:
                b = dict(b)
                if table == "audit_log":
                    self._seq += 1
                    b.setdefault("id", self._seq)
                    b.setdefault("user_id", uid)
                    b.setdefault("at", _now())
                    if b["user_id"] != uid:
                        return self._err(403, "new row violates row-level security policy")
                if table == "documents":
                    b.setdefault("uploaded_by", uid)
                b["updated_at"] = _now()
                if not self.visible(table, b, uid):
                    return self._err(403, "new row violates row-level security policy")
                ex = idx.get(tuple(str(b.get(c)) for c in pk))
                if ex is not None:
                    if not upsert:
                        return self._err(409, "duplicate key value violates unique constraint")
                    if not self.visible(table, ex, uid):
                        return self._err(403, "new row violates row-level security policy")
                    ex.update(b)
                else:
                    rows.append(b)
                    idx[tuple(str(b.get(c)) for c in pk)] = b
            return httpx.Response(201)
        if m == "PATCH":
            if table in ("tenant_members", "audit_log"):
                return httpx.Response(204)
            body = json.loads(req.content)
            for r in rows:
                if self.visible(table, r, uid) and self._match(r, flt):
                    r.update(body)
                    r["updated_at"] = _now()
            return httpx.Response(204)
        if m == "DELETE":
            if table in ("tenant_members", "audit_log"):
                return httpx.Response(204)
            self.tables[table] = [r for r in rows if not (self.visible(table, r, uid) and self._match(r, flt))]
            return httpx.Response(204)
        return self._err(405, "method")

    # ---------- RPC ----------
    def rpc(self, fn, args, uid):
        if fn == "create_tenant":
            mine = sorted(self.members(uid))
            if mine:
                return httpx.Response(200, json=mine[0])
            tid = str(uuid.uuid4())
            self.tables.setdefault("tenants", []).append(
                {"id": tid, "name": args.get("p_name") or "My workspace", "created_at": _now(),
                 "last_updated_at": None, "as_of_date": None})
            self.tables.setdefault("tenant_members", []).append(
                {"tenant_id": tid, "user_id": uid, "role": "owner"})
            self._seq += 1
            self.tables.setdefault("audit_log", []).append(
                {"id": self._seq, "tenant_id": tid, "user_id": uid, "at": _now(),
                 "action": "tenant_created", "detail": args.get("p_name") or ""})
            return httpx.Response(200, json=tid)
        if fn == "erase_tenant":
            tid = args["p_tenant"]
            if not any(r["tenant_id"] == tid and r["user_id"] == uid and r["role"] == "owner"
                       for r in self.tables.get("tenant_members", [])):
                return self._err(403, "not the owner of this workspace")
            for name, rows in self.tables.items():
                if name not in ("tenants", "tenant_members"):
                    self.tables[name] = [r for r in rows if r.get("tenant_id") != tid]
            self._seq += 1
            self.tables["audit_log"].append({"id": self._seq, "tenant_id": tid, "user_id": uid,
                                             "at": _now(), "action": "erase",
                                             "detail": f"tenant erased at {_now()}"})
            for t in self.tables["tenants"]:
                if t["id"] == tid:
                    t["last_updated_at"] = None
                    t["as_of_date"] = None
            return httpx.Response(204)
        return self._err(404, f"no function {fn}")

    # ---------- Storage ----------
    def _obj_ok(self, path, uid):
        return path.split("/", 1)[0] in self.members(uid)

    def storage(self, req, rest, uid):
        bucket, _, path = rest.partition("/")
        if bucket != "fleet-docs":
            return self._err(400, "Bucket not found")
        path = unquote(path)
        if req.method == "POST":
            if not self._obj_ok(path, uid):
                return self._err(403, "new row violates row-level security policy")
            self.objects[path] = (req.content, req.headers.get("content-type", ""))
            return httpx.Response(200, json={"Key": f"fleet-docs/{path}"})
        if req.method == "GET":
            if path not in self.objects or not self._obj_ok(path, uid):
                return self._err(400, "Object not found")
            return httpx.Response(200, content=self.objects[path][0])
        if req.method == "DELETE" and not path:
            gone = []
            for p in json.loads(req.content).get("prefixes", []):
                if p in self.objects and self._obj_ok(p, uid):
                    del self.objects[p]
                    gone.append({"name": p})
            return httpx.Response(200, json=gone)
        return self._err(405, "method")
