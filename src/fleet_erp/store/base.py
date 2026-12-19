"""
Repository interface + the backend-independent logic (preview / merge / save / erase /
export / table CRUD / documents).

A backend implements the small ``_primitive`` methods; everything a route calls lives
here, so SQLiteStore and SupabaseStore behave identically.

Isolation: every public method takes the caller (``Principal``) — never a tenant id.
The tenant is resolved from the caller's membership; backends must refuse access to
any other tenant (Supabase: Postgres RLS with the caller's JWT; SQLite: membership
check inside the repository on every call).
"""
from __future__ import annotations

import datetime as _dt
import json
import re
import threading
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

from fleet_erp.store import checks, schema
from fleet_erp.store.workbook import (canon, decode_cell, encode_cell, frame_to_rows,
                                      is_blank, key_dict, key_str, normalize_key, plain_cell,
                                      row_key, rows_to_frame, same, write_workbook)

NOTIF_COLS = ("id", "kind", "severity", "lease_id", "asset_id", "due_date", "title", "message",
              "doc_id", "created_at", "read_at", "dismissed_at")
CHOICES = ("keep_db", "take_file", "take_all_file")
_ALIASES = {"database": "keep_db", "db": "keep_db", "keep_database": "keep_db", "file": "take_file",
            "all_file": "take_all_file", "take_all": "take_all_file"}
_X02_SAMPLE = 20


# ───────────────────────── errors ─────────────────────────
class StoreError(Exception):
    status = 400

    def __init__(self, message: str, **extra):
        super().__init__(message)
        self.message = message
        self.extra = extra

    def detail(self):
        return {"message": self.message, **self.extra} if self.extra else self.message


class BadRequest(StoreError):
    status = 400


class Forbidden(StoreError):
    status = 403


class NotFound(StoreError):
    status = 404


class NoDatabase(StoreError):
    status = 409

    def __init__(self, message: str = "no database", **extra):
        super().__init__(message, **extra)


class Conflict(StoreError):
    status = 409


class Invalid(StoreError):
    status = 422


@dataclass(frozen=True)
class Principal:
    user_id: str
    token: str | None = None


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def _same_time(a, b) -> bool:
    if a == b:
        return True
    try:
        return pd.Timestamp(a) == pd.Timestamp(b)
    except (TypeError, ValueError):
        return False


def _as_of(rows_by_sheet: dict) -> str | None:
    for r in rows_by_sheet.get("Config", []):
        if canon(r["data"].get("Setting")).lower() == "as_of_date":
            v = canon(r["data"].get("Value"))
            return v or None
    return None


# ───────────────────────── the store ─────────────────────────
class Store(ABC):
    backend = "abstract"

    def __init__(self):
        self._pending: dict[str, dict] = {}       # user_id -> last preview (file rows)
        self._plock = threading.Lock()
        # In-process change log per tenant (nothing persisted): every write gets a sequence
        # number + the sheets / keys it touched, so an open session can patch just what changed
        # (api/db_routes.py fast refresh) and /db/status can say whether a session is current.
        self._log: dict[str, list[dict]] = {}
        self._seq: dict[str, int] = {}
        self._llock = threading.Lock()
        for name in ("_doc_insert", "_doc_update", "_doc_delete", "_erase_rows"):
            self._log_calls(name)

    def _log_calls(self, name: str) -> None:
        """Wrap a backend primitive (documents / erase) so each call is logged (tid = 3rd arg)."""
        fn = getattr(self, name)
        erase = name == "_erase_rows"

        def wrapped(ctx, tid, *a, **kw):
            out = fn(ctx, tid, *a, **kw)
            self._record(tid, {"*": set()} if erase else {}, docs=not erase)
            return out
        setattr(self, name, wrapped)

    # ---------- change log / version stamp ----------
    _LOG_KEEP = 500

    def _record(self, tid, sheets: dict, docs: bool = False, at: str | None = None, prev: str | None = None) -> None:
        if not tid:
            return
        with self._llock:
            seq = self._seq.get(tid, 0) + 1
            self._seq[tid] = seq
            log = self._log.setdefault(tid, [])
            log.append({"seq": seq, "sheets": {k: set(v) for k, v in sheets.items()}, "docs": docs, "at": at,
                        "prev": prev})
            del log[:-self._LOG_KEEP]

    def version(self, ctx) -> dict:
        """The database version: ``stamp`` = "<last_updated_at>#<write sequence>" — changes on every
        write (sheets or documents) made through this process; also when another process wrote
        (last_updated_at moves). None without a database."""
        t = self.tenant(ctx)
        if not t or not t.get("last_updated_at"):
            return {"tid": None, "at": None, "seq": 0, "stamp": None}
        tid, at = t["id"], str(t["last_updated_at"])
        with self._llock:
            seq = self._seq.get(tid, 0)
        return {"tid": tid, "at": at, "seq": seq, "stamp": f"{at}#{seq}"}

    def changes_since(self, old: dict | None, new: dict | None) -> list[dict] | None:
        """The logged writes between two ``version()`` results, oldest first, or None when they
        cannot be told exactly (other tenant, log trimmed / restarted, or a write this process
        did not make — last_updated_at moved without a logged write)."""
        if not old or not new or not old.get("tid") or old.get("tid") != new.get("tid"):
            return None
        if new["seq"] < old["seq"]:
            return None
        with self._llock:
            got = [e for e in self._log.get(new["tid"], []) if old["seq"] < e["seq"] <= new["seq"]]
        if len(got) != new["seq"] - old["seq"]:
            return None
        cur = old.get("at")             # each logged write must start from the stamp the previous one left
        for e in got:
            if e["at"]:
                if not _same_time(e["prev"], cur):
                    return None
                cur = e["at"]
        if not _same_time(cur, new.get("at")):
            return None
        return got

    # ---------- primitives every backend implements ----------
    @abstractmethod
    def tenant(self, ctx: Principal) -> dict | None:
        """The caller's tenant {id, name, created_at, last_updated_at, as_of_date} or None."""

    @abstractmethod
    def _create_tenant(self, ctx: Principal, name: str) -> dict: ...

    @abstractmethod
    def _update_tenant(self, ctx: Principal, tid: str, fields: dict) -> None: ...

    @abstractmethod
    def _sheet_meta(self, ctx: Principal, tid: str) -> dict[str, dict]:
        """{sheet: {"position": int, "columns": [..], "row_count": int}}"""

    @abstractmethod
    def _put_sheet_meta(self, ctx, tid, sheet, position, columns, row_count) -> None: ...

    @abstractmethod
    def _fetch_rows(self, ctx, tid, sheet) -> list[dict]: ...

    @abstractmethod
    def _upsert_rows(self, ctx, tid, sheet, rows: list[dict]) -> None: ...

    @abstractmethod
    def _delete_rows(self, ctx, tid, sheet, keys: list[tuple]) -> None: ...

    @abstractmethod
    def _audit(self, ctx, tid, action: str, detail: str) -> None: ...

    @abstractmethod
    def audit_log(self, ctx) -> list[dict]: ...

    @abstractmethod
    def _erase_rows(self, ctx, tid) -> None:
        """Delete every row of the tenant (sheets, meta, documents, audit) server-side,
        leave one audit line, reset last_updated_at/as_of_date. Files are removed by
        the caller beforehand."""

    @abstractmethod
    def _doc_insert(self, ctx, tid, doc: dict) -> None: ...

    @abstractmethod
    def _doc_update(self, ctx, tid, doc_id: str, fields: dict) -> None: ...

    @abstractmethod
    def _doc_get(self, ctx, tid, doc_id: str) -> dict | None: ...

    @abstractmethod
    def _doc_list(self, ctx, tid) -> list[dict]: ...

    @abstractmethod
    def _doc_delete(self, ctx, tid, doc_id: str) -> None: ...

    @abstractmethod
    def _notif_list(self, ctx, tid) -> list[dict]: ...

    @abstractmethod
    def _notif_upsert(self, ctx, tid, n: dict) -> None: ...

    @abstractmethod
    def _notif_update(self, ctx, tid, nid: str, fields: dict) -> None: ...

    @abstractmethod
    def _file_put(self, ctx, path: str, data: bytes, content_type: str) -> None: ...

    @abstractmethod
    def _file_get(self, ctx, path: str) -> bytes | None: ...

    @abstractmethod
    def _file_delete(self, ctx, paths: list[str]) -> None: ...

    # ---------- helpers ----------
    def _db_tenant(self, ctx) -> dict:
        t = self.tenant(ctx)
        if not t or not t.get("last_updated_at"):
            raise NoDatabase()
        return t

    def has_database(self, ctx) -> bool:
        t = self.tenant(ctx)
        return bool(t and t.get("last_updated_at"))

    @staticmethod
    def _spec(sheet: str) -> schema.SheetSpec:
        sp = schema.spec(sheet)
        if sp is None:
            raise NotFound(f"Unknown sheet '{sheet}'.")
        return sp

    def _all_rows(self, ctx, tid, meta, sheets=None) -> dict[str, list[dict]]:
        names = sheets if sheets is not None else list(meta)
        return {s: self._fetch_rows(ctx, tid, s) for s in names if s in meta}

    @staticmethod
    def _frames(meta: dict, rows: dict[str, list[dict]]) -> dict[str, pd.DataFrame]:
        order = sorted(meta, key=lambda s: meta[s]["position"])
        return {s: rows_to_frame(meta[s]["columns"], rows.get(s, [])) for s in order}

    # ---------- status / load / export ----------
    def status(self, ctx) -> dict:
        t = self.tenant(ctx)
        has = bool(t and t.get("last_updated_at"))
        counts = {}
        docs = 0
        if t and has:
            meta = self._sheet_meta(ctx, t["id"])
            counts = {s: meta[s]["row_count"] for s in sorted(meta, key=lambda s: meta[s]["position"])}
            docs = len(self._doc_list(ctx, t["id"]))
        return {"has_database": has, "backend": self.backend,
                "last_updated_at": t.get("last_updated_at") if t else None,
                "as_of_date": t.get("as_of_date") if t else None,
                "counts": counts, "documents": docs}

    def load_workbook(self, ctx) -> dict[str, pd.DataFrame]:
        t = self._db_tenant(ctx)
        meta = self._sheet_meta(ctx, t["id"])
        return self._frames(meta, self._all_rows(ctx, t["id"], meta))

    def export_excel(self, ctx) -> bytes:
        return write_workbook(self.export_sheets(ctx)[1])

    def export_sheets(self, ctx, only=None) -> tuple[list[str], list[tuple[str, pd.DataFrame]]]:
        """What export_excel writes, as (every sheet name in workbook order, [(name, frame)]) —
        ``only`` = the stored sheets to build frames for (None = all). The Documents sheet is
        always built (one list call) and comes last, as in the export."""
        t = self._db_tenant(ctx)
        meta = self._sheet_meta(ctx, t["id"])
        order = sorted(meta, key=lambda s: meta[s]["position"])
        want = order if only is None else [s for s in order if s in set(only)]
        frames = self._frames({s: meta[s] for s in want}, self._all_rows(ctx, t["id"], meta, want))
        sheets = [(s, frames[s]) for s in want]
        docs = self._doc_list(ctx, t["id"])
        if docs:
            recs = [[d.get(c.lower()) for c in schema.DOCUMENT_COLUMNS] for d in docs]
            sheets.append((schema.DOCUMENTS_SHEET,
                           pd.DataFrame(recs, columns=schema.DOCUMENT_COLUMNS)))
            order = order + [schema.DOCUMENTS_SHEET]
        return order, sheets

    # ---------- preview / save ----------
    def _diff(self, file: dict, db_rows: dict[str, list[dict]]) -> dict:
        """file = {sheet: {"columns": [...], "rows": [...]}} (encoded)."""
        sheets, conflicts, report = {}, [], []
        for sheet, f in file.items():
            sp = schema.BY_NAME[sheet]
            db_index = {r["key"]: r for r in db_rows.get(sheet, [])}
            seen: dict[tuple, int] = {}
            new = changed = unchanged = 0
            for r in f["rows"]:
                k = r["key"]
                if k in seen:
                    report.append(checks.item(
                        "K01", "error", sheet, key_str(k),
                        message=f"Duplicate key {key_dict(sp, k)} in the file (rows "
                                f"{seen[k] + 2} and {r['row_no'] + 2}); a key must be unique."))
                    continue
                seen[k] = r["row_no"]
                if not sp.by_position and all(p == "" for p in k):
                    report.append(checks.item(
                        "K01", "error", sheet, "", message=f"Row {r['row_no'] + 2} has an empty "
                        f"key ({', '.join(sp.keys)})."))
                    continue
                d = db_index.get(k)
                if d is None:
                    new += 1
                    continue
                diffs = [{"field": c, "file_value": plain_cell(r["data"].get(c)),
                          "db_value": plain_cell(d["data"].get(c))}
                         for c in f["columns"] if not same(r["data"].get(c), d["data"].get(c))]
                if not diffs:
                    unchanged += 1
                    continue
                changed += 1
                for x in diffs:      # one conflict item per differing field
                    conflicts.append({"sheet": sheet, "key": key_str(k), "key_values": key_dict(sp, k),
                                      **x})
                for x in diffs:
                    report.append(checks.item(
                        "X01", "conflict", sheet, key_str(k), x["field"], x["file_value"],
                        x["db_value"], f"{sheet} {key_str(k)}: {x['field']} is "
                        f"'{x['file_value']}' in the file but '{x['db_value']}' in the database."))
            missing = [k for k in db_index if k not in seen]
            if missing:
                report.append(checks.item(
                    "X02", "info", sheet, "; ".join(key_str(k) for k in missing[:_X02_SAMPLE]),
                    message=f"{len(missing)} {sheet} row(s) are in the database but not in the "
                            f"file — kept (a partial upload never deletes)."))
            sheets[sheet] = {"new": new, "changed": changed, "unchanged": unchanged,
                             "db_only": len(missing),
                             "columns_added": []}
        return {"sheets": sheets, "conflicts": conflicts, "report": report}

    @staticmethod
    def _encode_file(file_wb: dict[str, pd.DataFrame]) -> dict:
        out = {}
        for name, df in file_wb.items():
            sp = schema.spec(name)
            if sp is None or df is None:
                continue
            out[sp.name] = {"columns": [str(c) for c in df.columns],
                            "rows": frame_to_rows(sp, df)}
        return out

    @staticmethod
    def _merge_rows(sp: schema.SheetSpec, rows: dict, cols: list, file_rows: list[dict],
                    file_cols: list[str], decide) -> tuple[list[dict], list[str]]:
        """THE merge rule, shared by Excel save and in-app edits: new key → insert
        (appended after the last row, or at its file position into an empty sheet);
        same key + different value → the file/edit values win only if ``decide(sheet,
        key)``; columns the file doesn't carry keep the database value; rows missing
        from the file are untouched. Mutates ``rows``; returns (upserts, columns)."""
        cols = list(cols) + [c for c in file_cols if c not in cols]
        empty = not rows
        next_no = max([r["row_no"] for r in rows.values()] + [-1]) + 1
        ups, seen = [], set()
        for r in file_rows:
            k = r["key"]
            if k in seen or (not sp.by_position and all(p == "" for p in k)):
                continue
            seen.add(k)
            d = rows.get(k)
            if d is None:
                no = r["row_no"] if empty else next_no
                next_no = max(next_no, no) + 1
                nr = {"key": k, "row_no": no, "data": dict(r["data"])}
            else:
                if all(same(r["data"].get(c), d["data"].get(c)) for c in file_cols):
                    continue
                if not decide(sp.name, k):
                    continue
                nr = {"key": k, "row_no": d["row_no"], "data": {**d["data"], **r["data"]}}
            rows[k] = nr
            ups.append(nr)
        return ups, cols

    def _file_mutators(self, file: dict, decide) -> dict:
        def mk(f):
            def mutate(sp, rows, cols):
                ups, cols = self._merge_rows(sp, rows, cols, f["rows"], f["columns"], decide)
                return ups, [], cols
            return mutate
        return {sheet: mk(f) for sheet, f in file.items()}

    def preview(self, ctx, file_wb: dict[str, pd.DataFrame], ignored: list[str] | None = None) -> dict:
        file = self._encode_file(file_wb)
        if not file:
            raise Invalid("The workbook has no sheet that can be stored.",
                          sheets=sorted(file_wb))
        t = self.tenant(ctx)
        has = bool(t and t.get("last_updated_at"))
        meta = self._sheet_meta(ctx, t["id"]) if has else {}
        db_rows = self._all_rows(ctx, t["id"], meta, list(file)) if has else {}
        diff = self._diff(file, db_rows)
        report = diff["report"]
        if has:   # X01/X02 wording from track A's compare_workbooks when available
            stored = {s: df for s, df in file_wb.items() if schema.spec(s) is not None}
            ext = checks.compare(stored, self._frames({s: meta[s] for s in file if s in meta}, db_rows))
            if ext is not None:
                report = [r for r in report if r["code"] not in ("X01", "X02")] + ext
        # consistency of what the database would hold with every file value taken — the
        # same write path as /db/save and the Data editor, as a dry run
        try:
            dry = self._write(ctx, self._file_mutators(file, lambda s, k: True), dry_run=True,
                              create_name="")
            report += [r for r in dry["report"] if r["code"] not in ("X01", "X02")]
        except Invalid as e:
            report += [r for r in e.extra.get("report", []) if r["code"] not in ("X01", "X02")]
        with self._plock:
            self._pending[ctx.user_id] = {"file": file, "at": _now()}
        changes = [{"sheet": s, **c} for s, c in diff["sheets"].items()]
        return {"has_database": has, "changes": changes, "sheets": diff["sheets"],
                "conflicts": diff["conflicts"], "report": report,
                "blocking": len(checks.blocking(report)), "ignored_sheets": list(ignored or [])}

    def discard_preview(self, ctx) -> None:
        with self._plock:
            self._pending.pop(ctx.user_id, None)

    def has_preview(self, ctx) -> bool:
        return ctx.user_id in self._pending

    def _decider(self, resolutions: list[dict], conflicts: list[dict]):
        take_all, take_all_sheets, per_row = False, set(), {}
        for i, r in enumerate(resolutions or []):
            if not isinstance(r, dict):
                raise BadRequest(f"resolutions[{i}] must be an object.")
            choice = str(r.get("choice", "")).strip().lower()
            choice = _ALIASES.get(choice, choice)
            if choice not in CHOICES:
                raise BadRequest(f"resolutions[{i}].choice must be one of {', '.join(CHOICES)} "
                                 f"(or database / file).")
            sheet = r.get("sheet")
            sp = schema.spec(sheet) if sheet else None
            if sheet and sp is None:
                raise BadRequest(f"resolutions[{i}]: unknown sheet '{sheet}'.")
            if choice == "take_all_file":
                if sp is None:
                    take_all = True
                else:
                    take_all_sheets.add(sp.name)
                continue
            if sp is None:
                raise BadRequest(f"resolutions[{i}]: sheet is required for '{choice}'.")
            k = normalize_key(sp, r.get("key"))
            if k is None:
                raise BadRequest(f"resolutions[{i}]: key does not match {sp.name} key "
                                 f"({', '.join(sp.keys)}).")
            per_row[(sp.name, k)] = choice == "take_file"
        unresolved = []
        for c in conflicts:
            sp = schema.BY_NAME[c["sheet"]]
            k = normalize_key(sp, c["key_values"])
            if not (take_all or c["sheet"] in take_all_sheets or (c["sheet"], k) in per_row):
                unresolved.append(c)

        def decide(sheet, key):
            if (sheet, key) in per_row:
                return per_row[(sheet, key)]
            return take_all or sheet in take_all_sheets
        return decide, unresolved

    def save(self, ctx, resolutions: list[dict] | None = None, tenant_name: str = "") -> dict:
        with self._plock:
            pending = self._pending.get(ctx.user_id)
        if pending is None:
            raise Conflict("Nothing to save: upload a workbook to /db/preview first.")
        file = pending["file"]
        t = self.tenant(ctx)
        has = bool(t and t.get("last_updated_at"))
        meta = self._sheet_meta(ctx, t["id"]) if has else {}
        db_rows = self._all_rows(ctx, t["id"], meta, list(file)) if has else {}
        diff = self._diff(file, {s: db_rows.get(s, []) for s in file})
        dup = [r for r in diff["report"] if r["code"] == "K01"]
        if dup:
            raise Invalid("Errors must be fixed before saving to the database.", report=dup)
        decide, unresolved = self._decider(resolutions or [], diff["conflicts"])
        if unresolved:
            raise Conflict("Some rows differ between the file and the database: choose "
                           "keep_db / take_file (per row) or take_all_file.",
                           unresolved=unresolved)
        try:
            out = self._write(ctx, self._file_mutators(file, decide), action="save",
                              create_name=tenant_name or "My workspace")
        except Invalid as e:
            raise Invalid("Errors must be fixed before saving to the database.", **e.extra)
        summary = {}
        for c in out["changes"]:
            s_ = summary.setdefault(c["sheet"], {"inserted": 0, "updated": 0})
            if c["action"] in ("insert", "update"):
                s_[{"insert": "inserted", "update": "updated"}[c["action"]]] += 1
        for sheet in file:
            summary.setdefault(sheet, {"inserted": 0, "updated": 0})
        self.discard_preview(ctx)
        return {"ok": True, "last_updated_at": out["at"], "saved": summary, "report": out["report"]}

    # ---------- start from the app ----------
    def create_empty(self, ctx, name: str = "My workspace") -> dict:
        """Create the user's database with no rows (Data editor 'Start my database')."""
        if self.has_database(ctx):
            return {"ok": True, "created": False}
        today = _now()[:10]

        def config(sp, rows, cols):            # the data snapshot date = the day it was started
            r, fcols = self._build_row(sp, rows, [], {"Setting": "As_Of_Date", "Value": today}, None, 0)
            ups, cols = self._merge_rows(sp, rows, cols, [r], fcols, lambda s, k: True)
            return ups, [], cols
        out = self._write(ctx, {"Config": config}, action="create", create_name=name or "My workspace")
        return {"ok": True, "created": True, "last_updated_at": out["at"]}

    # ---------- erase ----------
    def erase(self, ctx, confirm) -> dict:
        if confirm != "ERASE":
            raise BadRequest('Type ERASE to confirm: body {"confirm": "ERASE"}.')
        t = self._db_tenant(ctx)
        tid = t["id"]
        paths = [d["file_path"] for d in self._doc_list(ctx, tid) if d.get("file_path")]
        if paths:
            self._file_delete(ctx, paths)
        self._erase_rows(ctx, tid)
        self.discard_preview(ctx)
        return {"ok": True, "erased": True, "files_deleted": len(paths)}

    # ---------- table CRUD (Data editor) ----------
    def table_get(self, ctx, sheet, limit: int | None = None, offset: int = 0) -> dict:
        sp = self._spec(sheet)
        t = self._db_tenant(ctx)
        meta = self._sheet_meta(ctx, t["id"])
        m = meta.get(sp.name)
        rows = sorted(self._fetch_rows(ctx, t["id"], sp.name), key=lambda r: r["row_no"]) if m else []
        stored_cols = m["columns"] if m else []
        cols = stored_cols + [c for c in schema.columns(sp.name) if c not in stored_cols]
        lists = None
        if "_Lists" in meta:
            lists = rows_to_frame(meta["_Lists"]["columns"], self._fetch_rows(ctx, t["id"], "_Lists"))
        events = None
        if sp.name == "Event_Costs" and "Events" in meta:      # Event_ID pick-list = the tenant's events
            events = rows_to_frame(meta["Events"]["columns"], self._fetch_rows(ctx, t["id"], "Events"))
        page = rows[offset: offset + limit if limit else None]
        return {"sheet": sp.name, "key": list(sp.keys), "keys": list(sp.keys), "columns": cols,
                "enums": schema.enums(sp.name, lists, events), "total": len(rows),
                **({"numeric": schema.numeric_columns(sp.name)} if schema.numeric_columns(sp.name) else {}),
                "rows": [{"_key": key_dict(sp, r["key"]),
                          **{c: plain_cell(r["data"].get(c)) for c in cols}} for r in page]}

    @staticmethod
    def _coerce(rows: list[dict], col: str, v):
        """Editor value (JSON) → stored cell, typed like the column's existing cells."""
        if isinstance(v, str) and v.strip() == "":
            return None
        if v is None or not isinstance(v, str):
            return encode_cell(v)
        kinds = {type(decode_cell(r["data"].get(col))).__name__ for r in rows[:200]
                 if r["data"].get(col) is not None}
        if "Timestamp" in kinds:
            ts = pd.to_datetime(v, errors="coerce")
            if not pd.isna(ts):
                return encode_cell(ts)
        if kinds & {"int", "float"}:
            try:
                f = float(v)
                return int(f) if f.is_integer() and kinds == {"int"} else f
            except ValueError:
                pass
        return v

    # ---------- THE write path (Excel save, Data editor, invoices) ----------
    def _write(self, ctx, mutators: dict, action: str = "edit", detail: dict | None = None,
               dry_run: bool = False, create_name: str | None = None) -> dict:
        """Apply ``{sheet: mutate(sp, rows, cols) -> (upserts, deleted keys, cols)}`` as ONE
        change: consistency-checked (errors the change introduces block it), written,
        sheet metadata + tenant.last_updated_at updated, audited (old values kept).
        Every write — Excel save, Data editor CRUD, invoice lines / approval — goes
        through here. ``create_name`` allows creating the database (first save);
        ``dry_run`` returns the changes + report without writing."""
        t = self.tenant(ctx)
        has = bool(t and t.get("last_updated_at"))
        if not has and create_name is None:
            raise NoDatabase()
        meta = self._sheet_meta(ctx, t["id"]) if has else {}
        all_rows = self._all_rows(ctx, t["id"], meta) if has else {}
        before = checks.consistency_checks(self._frames(meta, all_rows)) if meta else []
        new_meta, merged, plan, changes = dict(meta), dict(all_rows), {}, []
        for sheet, mutate in mutators.items():
            sp = schema.BY_NAME[sheet]
            rows = {r["key"]: r for r in all_rows.get(sheet, [])}
            old_rows = dict(rows)
            cols = list(meta[sheet]["columns"]) if sheet in meta else []
            ups, dels, cols = mutate(sp, rows, cols)
            for k in dels:
                rows.pop(k, None)
                changes.append({"sheet": sheet, "key": key_str(k), "action": "delete", "fields": {}})
            for r in ups:
                rows[r["key"]] = r
                old = old_rows.get(r["key"])
                fields = {c: {"old": plain_cell(old["data"].get(c)) if old else None,
                              "new": plain_cell(r["data"].get(c))}
                          for c in r["data"] if old is None or not same(old["data"].get(c), r["data"].get(c))}
                changes.append({"sheet": sheet, "key": key_str(r["key"]),
                                "action": "update" if old else "insert", "fields": fields})
            pos = meta[sheet]["position"] if sheet in meta else \
                max([m["position"] for m in new_meta.values()] + [-1]) + 1
            new_meta[sheet] = {"position": pos, "columns": cols, "row_count": len(rows)}
            merged[sheet] = list(rows.values())
            plan[sheet] = (ups, dels)
        after = checks.consistency_checks(self._frames(new_meta, merged))
        sig = lambda r: (r.get("code"), r.get("sheet"), str(r.get("key")), r.get("field"))  # noqa: E731
        old = {sig(r) for r in checks.blocking(before)}
        new_errs = [r for r in checks.blocking(after) if sig(r) not in old]
        if new_errs:
            raise Invalid("This change would introduce errors.", report=after)
        if dry_run:
            return {"ok": True, "dry_run": True, "changes": changes, "report": after}
        if t is None:
            t = self._create_tenant(ctx, create_name or "My workspace")
        tid = t["id"]
        out_rows = []
        for sheet, (ups, dels) in plan.items():
            if dels:
                self._delete_rows(ctx, tid, sheet, dels)
            if ups:
                self._upsert_rows(ctx, tid, sheet, ups)
            m = new_meta[sheet]
            if m != meta.get(sheet):
                self._put_sheet_meta(ctx, tid, sheet, m["position"], m["columns"], m["row_count"])
            sp = schema.BY_NAME[sheet]
            out_rows += [{"_sheet": sheet, "_key": key_dict(sp, r["key"]),
                          **{c: plain_cell(r["data"].get(c)) for c in m["columns"]}} for r in ups]
        at = _now()
        self._update_tenant(ctx, tid, {"last_updated_at": at, "as_of_date": _as_of(merged)})
        touched: dict[str, set] = {s: set() for s in plan}
        for c in changes:
            touched.setdefault(c["sheet"], set()).add(c["key"])
        self._record(tid, touched, at=at, prev=t.get("last_updated_at") if has else None)
        if detail is None:
            detail = {"changes": [
                {"sheet": c["sheet"], "key": c["key"], "action": c["action"],
                 **({"old": {f: v["old"] for f, v in c["fields"].items()}} if c["action"] == "update" else {})}
                for c in changes[:2000]], "total": len(changes)}
        self._audit(ctx, tid, action, json.dumps(detail, default=str))
        return {"ok": True, "at": at, "changes": changes, "report": after, "rows": out_rows}

    def _edit(self, ctx, sheet, mutate) -> dict:
        sp = self._spec(sheet)
        return self._write(ctx, {sp.name: mutate})

    def upsert_records(self, ctx, records: dict[str, list[dict]], action: str = "edit",
                       dry_run: bool = False) -> dict:
        """Insert-or-merge plain row dicts by key into several sheets (same merge rule)."""
        def mk(recs):
            def mutate(sp, rows, cols):
                file_rows, fcols = [], []
                for i, rec in enumerate(recs):
                    r, fcols = self._build_row(sp, rows, fcols, rec, None, i)
                    file_rows.append(r)
                ups, cols = self._merge_rows(sp, rows, cols, file_rows, fcols, lambda s, k: True)
                return ups, [], cols
            return mutate
        return self._write(ctx, {schema.BY_NAME[s].name: mk(r) for s, r in records.items() if r},
                           action=action, dry_run=dry_run)

    def apply_rows(self, ctx, upserts: dict[str, list[dict]] | None = None,
                   deletes: dict[str, list[dict]] | None = None, action: str = "edit",
                   dry_run: bool = False) -> dict:
        """Several sheets in ONE change: ``upserts`` = {sheet: [row dicts]} merged by key (columns sent
        win, also blanks; columns not sent keep their value), ``deletes`` = {sheet: [key dicts]} (a key
        that is not there is skipped). Used by the engine / APU replacement and the balance carry."""
        upserts, deletes = dict(upserts or {}), dict(deletes or {})

        def mk(sheet):
            recs, gone = upserts.get(sheet) or [], deletes.get(sheet) or []

            def mutate(sp, rows, cols):
                dels = []
                for kd in gone:
                    k = normalize_key(sp, kd)
                    if k is not None and k in rows:
                        rows.pop(k)
                        dels.append(k)
                file_rows, fcols = [], []
                for i, rec in enumerate(recs):
                    r, fcols = self._build_row(sp, rows, fcols, rec, None, i)
                    file_rows.append(r)
                ups, cols = self._merge_rows(sp, rows, cols, file_rows, fcols, lambda s, k: True)
                return ups, dels, cols
            return mutate
        sheets = [s for s in dict.fromkeys(list(upserts) + list(deletes)) if upserts.get(s) or deletes.get(s)]
        if not sheets:
            raise BadRequest("Nothing to save.")
        return self._write(ctx, {schema.BY_NAME[s].name: mk(s) for s in sheets}, action=action, dry_run=dry_run)

    def set_escalation(self, ctx, lease_id: str, event_id: str, unit_id: str | None, year: int,
                       pct: float | None, onward: bool = False) -> dict:
        """Escalation % for one year ("2027") or from that year onward ("2027+") on a lease event's
        Params.escalation_schedule; pct None removes the entry. Every Lease_Events row of that
        lease / event / unit (all periods) is updated in one change."""
        try:
            year = int(year)
        except (TypeError, ValueError):
            raise BadRequest("year must be a number, e.g. 2027.")
        key = f"{year}+" if onward else str(year)

        def mutate(sp, rows, cols):
            ups = []
            for k, r in rows.items():
                d = r["data"]
                if str(d.get("Lease_ID") or "") != str(lease_id) or str(d.get("Event_ID") or "") != str(event_id) \
                        or str(d.get("Unit_ID") or "") != str(unit_id or ""):
                    continue
                try:
                    p = json.loads(d.get("Params")) if isinstance(d.get("Params"), str) and d.get("Params").strip() else (d.get("Params") or {})
                except ValueError:
                    p = {}
                if not isinstance(p, dict):
                    p = {}
                sch = dict(p.get("escalation_schedule") or {})
                if onward:        # a new "from … onward" replaces single-year entries after it
                    sch = {k2: v for k2, v in sch.items() if not (str(k2)[:4].isdigit() and int(str(k2)[:4]) > year)}
                sch.pop(str(year), None)
                sch.pop(f"{year}+", None)
                if pct is not None:
                    sch[key] = float(pct)
                p["escalation_schedule"] = sch
                if not sch:
                    p.pop("escalation_schedule")
                nr = {"key": k, "row_no": r["row_no"], "data": {**d, "Params": json.dumps(p) if p else None}}
                rows[k] = nr
                ups.append(nr)
            if not ups:
                raise NotFound(f"No rate for {lease_id} / {event_id}{' / ' + unit_id if unit_id else ''}.")
            cols = cols + ([] if "Params" in cols else ["Params"])
            return ups, [], cols
        out = self._write(ctx, {"Lease_Events": mutate}, action="escalation")
        return {"ok": True, "report": out["report"]}

    def put_rate_table(self, ctx, table_id: str | None = None, rows: list[dict] | None = None,
                       link: dict | None = None, dry_run: bool = False, *, tables: list[dict] | None = None,
                       links: list[dict] | None = None, lease: dict | None = None) -> dict:
        """Save rate tables as a whole (a table's rows not sent are removed) and, in the SAME
        change, the rows that use them: ``links`` = [{"sheet": "Lease_Events" | "Rate_History",
        "row": {...}}] (merged by key) — e.g. the 2025 table on Lease_Events and the 2026 table
        on Rate_History from 2026-01-01. ``lease`` = a Leases row created only if its Lease_ID
        does not exist yet (the lease of an aircraft / engine / APU picked in the wizard).
        Single-table form: table_id + rows + link."""
        tables = list(tables or []) + ([{"table_id": table_id, "rows": rows}] if table_id or rows else [])
        links = list(links or []) + ([link] if link else [])
        if not tables and not links:
            raise BadRequest("No rate table to save.")
        clean = []
        for t in tables:
            tid = str((t or {}).get("table_id") or "").strip()
            trows = (t or {}).get("rows")
            if not tid:
                raise BadRequest("Rate_Table_ID is required.")
            if not isinstance(trows, list) or not trows:
                raise BadRequest(f"Rate table {tid} has no rows.")
            clean.append((tid, trows))

        def table(sp, existing, cols):
            built, fcols, ids = [], [], {tid for tid, _ in clean}
            for tid, trows in clean:
                for i, v in enumerate(trows):
                    if not isinstance(v, dict):
                        raise BadRequest("Each table row must be an object {Ratio, Derate, Derate_To, Rate}.")
                    r, fcols = self._build_row(sp, existing, fcols, {**v, "Rate_Table_ID": tid}, None, i)
                    built.append(r)
            new_keys = {r["key"] for r in built}
            dels = [k for k in existing if str(k[0]) in ids and k not in new_keys]
            ups, cols = self._merge_rows(sp, existing, cols, built, fcols, lambda s, k: True)
            return ups, dels, cols

        mutators: dict = {"Rate_Tables": table} if clean else {}      # none = a single rate
        by_sheet: dict[str, list[dict]] = {}
        for ln in links:
            sheet = str((ln or {}).get("sheet") or "")
            if sheet not in ("Lease_Events", "Rate_History", "Fleet", "Components", "Leases"):
                raise BadRequest("link.sheet must be Lease_Events, Rate_History, Fleet, Components or Leases.")
            by_sheet.setdefault(sheet, []).append(dict(ln.get("row") or {}))
        if len(clean) == 1:          # one table: links that name neither a table nor a rate use it
            for sh, rs in by_sheet.items():
                if sh not in ("Lease_Events", "Rate_History"):
                    continue
                for r in rs:
                    if "Rate_Table_ID" not in r and r.get("Rate") in (None, ""):
                        r["Rate_Table_ID"] = clean[0][0]

        def merge(rs):
            def m(sp, existing, cols):
                built, fcols = [], []
                for i, v in enumerate(rs):
                    r, fcols = self._build_row(sp, existing, fcols, v, None, i)
                    built.append(r)
                ups, cols = self._merge_rows(sp, existing, cols, built, fcols, lambda s, k: True)
                return ups, [], cols
            return m
        for sheet, rs in by_sheet.items():
            mutators[sheet] = merge(rs)
        if lease and str(lease.get("Lease_ID") or "").strip() and "Leases" not in mutators:
            def add_lease(sp, existing, cols):
                r, fcols = self._build_row(sp, existing, [], lease, None, 0)
                if r["key"] in existing:      # never overwrite an existing lease
                    return [], [], cols
                ups, cols = self._merge_rows(sp, existing, cols, [r], fcols, lambda s, k: True)
                return ups, [], cols
            mutators["Leases"] = add_lease
        out = self._write(ctx, mutators, action="rate_table", dry_run=dry_run)
        return {"ok": True, "tables": [tid for tid, _ in clean], "table_id": clean[0][0] if clean else None,
                "rows": sum(len(r) for _, r in clean), "report": out["report"],
                **({"dry_run": True} if dry_run else {})}

    def delete_rate(self, ctx, lease_id: str, event_id: str, unit_id: str | None = None,
                    drop_tables: bool = False, dry_run: bool = False) -> dict:
        """Delete one rate (alignment #7) in ONE change: its Lease_Events rows (every period) and its
        Rate_History rows; with ``drop_tables`` also the Rate_Tables rows of tables no other
        Lease_Events / Rate_History row (any lease) uses. Ids are compared trimmed.
        → {ok, removed: {lease_events, rate_history, rate_tables: [ids]}} (dry_run: nothing written)."""
        txt = lambda v: "" if v is None else str(plain_cell(v)).strip()      # noqa: E731
        lid, eid, uid = txt(lease_id), txt(event_id), txt(unit_id)
        unit = lambda d: "" if txt(d.get("Unit_ID")).lower() in ("nan", "none") else txt(d.get("Unit_ID"))   # noqa: E731
        same = lambda d: (txt(d.get("Lease_ID")) == lid and txt(d.get("Event_ID")) == eid       # noqa: E731
                          and unit(d) == uid)
        t = self._db_tenant(ctx)
        meta = self._sheet_meta(ctx, t["id"])
        rows = self._all_rows(ctx, t["id"], meta, ["Lease_Events", "Rate_History", "Rate_Tables"])
        data = lambda sheet: [r.get("data", r) for r in rows.get(sheet, [])]                   # noqa: E731
        ev = [d for d in data("Lease_Events") if same(d)]
        if not ev:
            raise NotFound(f"No rate {eid}{' ' + uid if uid else ''} on lease {lid}.")
        rh = [d for d in data("Rate_History") if same(d)]
        drop: list[str] = []
        if drop_tables:
            mine = {txt(d.get("Rate_Table_ID")) for d in ev + rh} - {""}
            others = {txt(d.get("Rate_Table_ID")) for sh in ("Lease_Events", "Rate_History") for d in data(sh)
                      if not same(d)} - {""}
            have = {txt(d.get("Rate_Table_ID")) for d in data("Rate_Tables")}
            drop = sorted(x for x in mine - others if x in have)

        def deleter(pred):
            def mutate(sp, existing, cols):
                keys = [k for k, r in existing.items() if pred(r.get("data", r))]
                for k in keys:
                    existing.pop(k)
                return [], keys, cols
            return mutate
        mutators = {"Lease_Events": deleter(lambda d: same(d))}
        if rh:
            mutators["Rate_History"] = deleter(lambda d: same(d))
        if drop:
            mutators["Rate_Tables"] = deleter(lambda d: txt(d.get("Rate_Table_ID")) in drop)
        removed = {"lease_events": len(ev), "rate_history": len(rh), "rate_tables": drop}
        if dry_run:
            return {"ok": True, "dry_run": True, "removed": removed}
        out = self._write(ctx, mutators, action="delete_rate")
        return {**out, "ok": True, "removed": removed}

    def move_opening_balance(self, ctx, lease_id: str, event_id: str, unit_id: str | None, as_of: str,
                             to_event_id: str, to_unit_id: str | None, dry_run: bool = False) -> dict:
        """Move an MR_Opening_Balances row with no matching rate (an orphan) to a rate of the lease, in
        ONE change (the row is re-keyed: Event_ID / Unit_ID). Ids compared trimmed, the date by day."""
        txt = lambda v: "" if v is None or str(plain_cell(v)).strip().lower() in ("nan", "none") \
            else str(plain_cell(v)).strip()                                                      # noqa: E731
        day = lambda v: txt(v)[:10]                                                               # noqa: E731
        lid, eid, uid, d = txt(lease_id), txt(event_id), txt(unit_id), day(as_of)
        teid, tuid = txt(to_event_id), txt(to_unit_id)
        if not teid:
            raise BadRequest("to_event_id is required.")
        if (teid, tuid) == (eid, uid):
            raise BadRequest("The balance is already on that rate.")
        t = self._db_tenant(ctx)
        meta = self._sheet_meta(ctx, t["id"])
        rows = self._all_rows(ctx, t["id"], meta, ["Lease_Events", "MR_Opening_Balances"])
        if not any(txt(r["data"].get("Lease_ID")) == lid and txt(r["data"].get("Event_ID")) == teid
                   and txt(r["data"].get("Unit_ID")) == tuid for r in rows.get("Lease_Events", [])):
            raise NotFound(f"No rate {teid}{' ' + tuid if tuid else ''} on lease {lid}.")
        src = [r for r in rows.get("MR_Opening_Balances", [])
               if txt(r["data"].get("Lease_ID")) == lid and txt(r["data"].get("Event_ID")) == eid
               and txt(r["data"].get("Unit_ID")) == uid and day(r["data"].get("As_Of_Date")) == d]
        if not src:
            raise NotFound(f"No balance {eid}{' ' + uid if uid else ''} on {d} for lease {lid}.")
        if any(txt(r["data"].get("Lease_ID")) == lid and txt(r["data"].get("Event_ID")) == teid
               and txt(r["data"].get("Unit_ID")) == tuid and day(r["data"].get("As_Of_Date")) == d
               for r in rows.get("MR_Opening_Balances", [])):
            raise Conflict(f"The rate {teid}{' ' + tuid if tuid else ''} already has a balance on {d} — remove one first.")
        old = src[0]

        def mutate(sp, existing, cols):
            data = {**{c: decode_cell(v) for c, v in old["data"].items()}, "Event_ID": teid, "Unit_ID": tuid or None}
            note = txt(data.get("Notes"))
            data["Notes"] = "; ".join(x for x in (note, f"moved from {eid}{' ' + uid if uid else ''}") if x)
            r, cols2 = self._build_row(sp, existing, cols, data, None, old.get("row_no", 0))
            existing.pop(old["key"], None)
            return [r], [old["key"]], cols2
        out = self._write(ctx, {"MR_Opening_Balances": mutate}, action="move_balance", dry_run=dry_run)
        return {**out, "ok": True, "moved": {"from": {"event_id": eid, "unit_id": uid or None, "as_of": d},
                                             "to": {"event_id": teid, "unit_id": tuid or None, "as_of": d}}}

    def _build_row(self, sp, rows, cols, values: dict, base: dict | None, row_no: int,
                   position_key: str | None = None):
        if not isinstance(values, dict):
            raise BadRequest("row must be an object {column: value}.")
        existing = list(rows.values())
        data = dict(base or {})
        numeric = schema.NUMERIC_COLUMNS.get(sp.name, ())
        for c, v in values.items():
            if c == "_key":
                continue
            data[str(c)] = self._coerce(existing, str(c), v)
            if str(c) in numeric and isinstance(data[str(c)], str):      # typed number in a numeric column
                try:
                    f = float(data[str(c)].replace(",", ""))
                    if f == f and abs(f) != float("inf"):
                        data[str(c)] = int(f) if f.is_integer() else f
                except ValueError:
                    pass
        cols = cols + [str(c) for c in values if c != "_key" and str(c) not in cols]
        k = (position_key,) if sp.by_position else row_key(sp, data, row_no)
        if not sp.by_position and all(p == "" for p in k):
            raise Invalid(f"{sp.name}: key columns {', '.join(sp.keys)} are required.")
        return {"key": k, "row_no": row_no, "data": data}, cols

    def rename_lease(self, ctx, old_id: str, new_id: str) -> dict:
        """Change a Lease_ID everywhere it is used, in ONE change: every sheet with a Lease_ID
        column, the rate tables named after the lease ("<id>-PRSV-2025") and the links to them,
        then the documents filed under the lease."""
        old, new = canon(old_id), canon(new_id)
        if not new:
            raise BadRequest("The new lease ID is empty.")
        if new == old:
            return {"ok": True, "lease_id": new, "changed": 0}
        sheets = [sp.name for sp in schema.SHEETS
                  if not sp.by_position and ("Lease_ID" in schema.columns(sp.name) or sp.name == "Rate_Tables")]
        pre = f"{old}-"

        def ren_table(v):
            c = canon(v)
            return new + c[len(old):] if c.startswith(pre) else v

        def mk(name):
            def mutate(sp, rows, cols):
                if name == "Leases":
                    if old not in {k[0] for k in rows}:
                        raise NotFound(f"No lease {old}.")
                    if new in {k[0] for k in rows}:
                        raise Conflict(f"A lease {new} already exists.")
                ups, dels = [], []
                for k, r in list(rows.items()):
                    d = dict(r["data"])
                    if "Lease_ID" in d and canon(d.get("Lease_ID")) == old:
                        d["Lease_ID"] = new
                    if d.get("Rate_Table_ID") not in (None, ""):
                        d["Rate_Table_ID"] = ren_table(d["Rate_Table_ID"])
                    if d == r["data"]:
                        continue
                    nk = normalize_key(sp, d)
                    ups.append({"key": nk, "row_no": r["row_no"], "data": d})
                    if nk != k:
                        dels.append(k)
                return ups, dels, cols
            return mutate
        out = self._write(ctx, {n: mk(n) for n in sheets}, action="rename lease", detail={"from": old, "to": new})
        moved = 0
        for doc in self.doc_list(ctx):
            if canon(doc.get("lease_id")) == old:
                try:
                    self.doc_update(ctx, doc["doc_id"], {"lease_id": new})
                    moved += 1
                except Exception:
                    pass
        return {"ok": True, "lease_id": new, "documents": moved, "report": out.get("report", [])}

    def table_insert(self, ctx, sheet, values: dict) -> dict:
        def mutate(sp, rows, cols):
            pk = str(max([int(k[0]) for k in rows] + [-1]) + 1) if sp.by_position else None
            r, fcols = self._build_row(sp, rows, [], values, None, 0, pk)
            if r["key"] in rows:
                raise Conflict(f"{sp.name} already has a row {key_dict(sp, r['key'])}.")
            ups, cols = self._merge_rows(sp, rows, cols, [r], fcols, lambda s, k: True)
            return ups, [], cols
        return self._edit(ctx, sheet, mutate)

    def table_update(self, ctx, sheet, values: dict, key=None) -> dict:
        def mutate(sp, rows, cols):
            src = key if key is not None else (
                values.get("_key") if isinstance(values, dict) and "_key" in values else values)
            k = normalize_key(sp, src) if src is not None else None
            if k is None or k not in rows:
                raise NotFound(f"{sp.name}: no row with key {src}.")
            old = rows[k]
            r, fcols = self._build_row(sp, rows, [], values, old["data"], old["row_no"],
                                       k[0] if sp.by_position else None)
            dels = []
            if r["key"] != k:                      # key change = rename
                if r["key"] in rows:
                    raise Conflict(f"{sp.name} already has a row {key_dict(sp, r['key'])}.")
                rows.pop(k)
                dels = [k]
                rows[r["key"]] = {**r, "data": {}}
            ups, cols = self._merge_rows(sp, rows, cols, [r], list(r["data"]), lambda s, k_: True)
            return ups, dels, cols
        return self._edit(ctx, sheet, mutate)

    def table_delete_where(self, ctx, sheet, pred) -> dict:
        """Delete the rows of one sheet for which pred(row) is true."""
        def mutate(sp, rows, cols):
            keys = [k for k, r in rows.items() if pred(r.get("data", r))]
            for k in keys:
                rows.pop(k)
            return [], keys, cols
        return self._edit(ctx, sheet, mutate)

    def table_clear(self, ctx, sheet) -> dict:
        """Delete every row of one sheet."""
        def mutate(sp, rows, cols):
            keys = list(rows)
            for k in keys:
                rows.pop(k)
            return [], keys, cols
        return self._edit(ctx, sheet, mutate)

    def table_delete(self, ctx, sheet, key) -> dict:
        def mutate(sp, rows, cols):
            k = normalize_key(sp, key)
            if k is None or k not in rows:
                raise NotFound(f"{sp.name}: no row with key {key}.")
            return [], [k], cols
        return self._edit(ctx, sheet, mutate)

    # ---------- documents ----------
    def doc_put(self, ctx, data: bytes, file_name: str, content_type: str, meta: dict) -> dict:
        t = self._db_tenant(ctx)
        tid = t["id"]
        kind = str(meta.get("kind") or "Other").strip().title()
        if kind not in schema.DOCUMENT_KINDS:
            raise BadRequest(f"kind must be one of {', '.join(schema.DOCUMENT_KINDS)}.")
        doc_id = str(uuid.uuid4())
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", file_name or "document")[-120:] or "document"
        path = f"{tid}/{kind.lower()}/{doc_id}/{safe}"
        doc = {"doc_id": doc_id, "kind": kind, "file_path": path, "file_name": file_name or safe,
               "content_type": content_type or "application/octet-stream",
               "size_bytes": len(data), "lease_id": meta.get("lease_id") or None,
               "asset_id": meta.get("asset_id") or None, "year": meta.get("year"),
               "month": meta.get("month"), "uploaded_at": _now(), "extraction_status": "none",
               "status": "uploaded",
               "notes": meta.get("notes") or None}
        self._file_put(ctx, path, data, doc["content_type"])
        try:
            self._doc_insert(ctx, tid, doc)
        except Exception:
            self._file_delete(ctx, [path])
            raise
        self._audit(ctx, tid, "document_added", json.dumps({"doc_id": doc_id, "kind": kind,
                                                            "file_name": doc["file_name"]}))
        return doc

    def doc_list(self, ctx) -> list[dict]:
        t = self.tenant(ctx)
        if not t or not t.get("last_updated_at"):
            return []
        return sorted(self._doc_list(ctx, t["id"]), key=lambda d: d.get("uploaded_at") or "")

    def doc_get(self, ctx, doc_id: str) -> dict:
        t = self._db_tenant(ctx)
        d = self._doc_get(ctx, t["id"], str(doc_id))
        if d is None:
            raise NotFound("Document not found.")
        return d

    def doc_file(self, ctx, doc_id: str) -> tuple[bytes, dict]:
        d = self.doc_get(ctx, doc_id)
        data = self._file_get(ctx, d["file_path"])
        if data is None:
            raise NotFound("Document file not found.")
        return data, d

    def doc_update(self, ctx, doc_id: str, fields: dict) -> dict:
        t = self._db_tenant(ctx)
        self.doc_get(ctx, doc_id)
        self._doc_update(ctx, t["id"], str(doc_id), fields)
        return self.doc_get(ctx, doc_id)

    def doc_delete(self, ctx, doc_id: str) -> dict:
        t = self._db_tenant(ctx)
        d = self.doc_get(ctx, doc_id)
        self._file_delete(ctx, [d["file_path"]])
        self._doc_delete(ctx, t["id"], d["doc_id"])
        self._audit(ctx, t["id"], "document_deleted", json.dumps({"doc_id": d["doc_id"]}))
        return {"ok": True}

    def invoice_lines(self, ctx, doc_id: str) -> list[dict]:
        t = self._db_tenant(ctx)
        d = self.doc_get(ctx, doc_id)
        rows = sorted(self._fetch_rows(ctx, t["id"], "Invoice_Lines"), key=lambda r: r["row_no"])
        return [{c: plain_cell(v) for c, v in r["data"].items()} for r in rows
                if canon(r["data"].get("Doc_ID")) == d["doc_id"]]

    def all_invoice_lines(self, ctx) -> list[dict]:
        """Every Invoice_Lines row of the tenant (pending, approved and rejected) — Invoice Controlling."""
        t = self.tenant(ctx)
        if not t or not t.get("last_updated_at"):
            return []
        rows = sorted(self._fetch_rows(ctx, t["id"], "Invoice_Lines"), key=lambda r: r["row_no"])
        return [{c: plain_cell(v) for c, v in r["data"].items()} for r in rows]

    def save_invoice_lines(self, ctx, doc_id: str, lines: list[dict], header: dict | None = None) -> dict:
        """Replace the Invoice_Lines of one document (Approved = FALSE) and move it to
        pending_approval. Unapproved lines only feed the reconciliation — never the
        calculations. An approved invoice cannot be changed."""
        d = self.doc_get(ctx, doc_id)
        if d.get("status") in schema.APPROVED_STATUSES:
            raise Conflict("This invoice is already approved.")
        if not isinstance(lines, list) or not all(isinstance(x, dict) for x in lines):
            raise BadRequest("lines must be a list of objects.")
        from fleet_erp.store import invoices as _inv
        if any(_inv.line_state(x) == "approved" for x in self.invoice_lines(ctx, doc_id)):
            raise Conflict("Lines of this invoice are already approved.")      # Invoice Controlling (per line)
        t = self._db_tenant(ctx)

        def mutate(sp_, rows, cols):
            dels = [k for k, r in rows.items() if canon(r["data"].get("Doc_ID")) == d["doc_id"]]
            cols = cols + [c for c in schema.INVOICE_LINE_COLUMNS if c not in cols]
            remaining = [r for k, r in rows.items() if k not in set(dels)]
            no = max([r["row_no"] for r in remaining] + [-1]) + 1
            ups = []
            for i, line in enumerate(lines, start=1):
                if "allocation_confidence" in line and "Allocation_Confidence" not in line:
                    line = {**line, "Allocation_Confidence": line["allocation_confidence"]}
                vals = {c: line.get(c) for c in schema.INVOICE_LINE_COLUMNS if c in line}
                vals["Doc_ID"] = d["doc_id"]
                vals["Approved"] = False
                if is_blank(vals.get("Line_No")):
                    vals["Line_No"] = i
                r, cols = self._build_row(sp_, {k: rows[k] for k in rows}, cols, vals, None, no + i - 1)
                if r["key"] in {u["key"] for u in ups}:
                    raise Invalid(f"Duplicate Line_No {vals['Line_No']} in the lines.")
                ups.append(r)
            return ups, [k for k in dels if k not in {u["key"] for u in ups}], cols
        out = self._edit(ctx, "Invoice_Lines", mutate)
        fields = {"extraction_status": "reviewed", "status": "pending_approval"}
        for k in ("invoice_no", "invoice_date", "lessor", "currency", "total_amount", "extraction_status"):
            if header and header.get(k) not in (None, ""):
                fields[k] = header[k]
        if "invoice_date" in fields:      # a date column in Postgres: ISO or nothing
            raw = str(fields["invoice_date"]).strip()
            iso = len(raw) >= 10 and raw[4:5] == "-"
            ts = pd.to_datetime(raw, errors="coerce", dayfirst=not iso)
            fields["invoice_date"] = None if pd.isna(ts) else ts.strftime("%Y-%m-%d")
        self._doc_update(ctx, t["id"], d["doc_id"], fields)
        self.notify(ctx, {"id": f"invoice_pending_approval:{d['doc_id']}", "kind": "invoice_pending_approval",
                          "severity": "info", "lease_id": d.get("lease_id"), "asset_id": d.get("asset_id"),
                          "doc_id": d["doc_id"],
                          "title": f"Invoice {fields.get('invoice_no') or d.get('invoice_no') or d.get('file_name')} "
                                   f"waiting for approval",
                          "message": f"{len(lines)} line(s) read; review the allocation and approve or reject."})
        return {**out, "lines": len(lines), "status": "pending_approval"}

    def approve_invoice(self, ctx, doc_id: str, post_to_ledger: bool = True, apply: bool = True,
                        differences: list[dict] | None = None, acknowledge: bool = False,
                        cashflows=None) -> dict:
        """Approval (SCHEMA §7.1 step 6): lines → Approved, invoiced MR amounts →
        MR_Ledger (moves the MR balance per component). Utilisation is NEVER changed.
        ``apply=False`` = the approval preview. With differences, ``acknowledge`` is
        required and the status becomes approved_with_difference."""
        from fleet_erp.store import invoices
        d = self.doc_get(ctx, doc_id)
        if d.get("status") in schema.APPROVED_STATUSES:
            raise Conflict("This invoice is already approved.")
        lines = self.invoice_lines(ctx, doc_id)
        if not lines:
            raise Invalid("The invoice has no lines: read it or enter its lines first.")
        unallocated = [ln for ln in lines if str(ln.get("Line_Type") or "Other") != "Other"
                       and (is_blank(ln.get("Lease_ID")) or str(ln.get("Allocation") or "") == "unallocated")]
        wb = self.load_workbook(ctx)
        ledger = invoices.approval_ledger_rows(lines, wb, cashflows) if post_to_ledger else []
        diffs = list(differences or [])
        status = "approved_with_difference" if diffs else "approved"
        records = {"Invoice_Lines": [{**ln, "Approved": True} for ln in lines]}
        if ledger:
            records["MR_Ledger"] = ledger
        base = {"doc_id": d["doc_id"], "status_after": status, "post_to_ledger": bool(post_to_ledger),
                "ledger": invoices.ledger_view(ledger), "ledger_rows": ledger,
                "balances": invoices.balances(ledger, wb), "flagged": len(diffs),
                "differences": diffs, "unallocated": unallocated}
        if not apply:
            res = self.upsert_records(ctx, records, dry_run=True)
            return {**base, "changes": res["changes"], "report": res["report"], "applied": False}
        if unallocated:
            raise Invalid("Allocate every line (lease / event / unit) before approving.",
                          unallocated=unallocated)
        if diffs and not acknowledge:
            raise Invalid(f"The invoice has {len(diffs)} difference(s) against the calculation: "
                          "approve with acknowledge_differences = true.", flagged=len(diffs),
                          differences=diffs)
        res = self.upsert_records(ctx, records, action="invoice_approved")
        t = self._db_tenant(ctx)
        self._doc_update(ctx, t["id"], d["doc_id"], {"status": status, "approved_by": ctx.user_id,
                                                     "approved_at": _now(), "reject_reason": None})
        self._resolve_pending(ctx, d)
        if diffs:      # stays flagged permanently — never auto-cleared
            self.notify(ctx, {"id": f"invoice_difference:{d['doc_id']}", "kind": "invoice_difference",
                              "severity": "warning", "lease_id": d.get("lease_id"),
                              "asset_id": d.get("asset_id"), "doc_id": d["doc_id"],
                              "title": f"Invoice {d.get('invoice_no') or d.get('file_name')} approved "
                                       f"with {len(diffs)} difference(s)",
                              "message": "; ".join(str(x.get("message") or x.get("key") or "")
                                                   for x in diffs[:5])})
        return {**base, "changes": res["changes"], "report": res["report"], "applied": True,
                "status": status}

    def _resolve_pending(self, ctx, d):
        t = self._db_tenant(ctx)
        nid = f"invoice_pending_approval:{d['doc_id']}"
        if any(n["id"] == nid for n in self._notif_list(ctx, t["id"])):
            self._notif_update(ctx, t["id"], nid, {"dismissed_at": _now()})

    def reject_invoice(self, ctx, doc_id: str, reason: str) -> dict:
        d = self.doc_get(ctx, doc_id)
        if d.get("status") in schema.APPROVED_STATUSES:
            raise Conflict("This invoice is already approved.")
        if not str(reason or "").strip():
            raise BadRequest("A reason is required to reject an invoice.")
        t = self._db_tenant(ctx)
        self._doc_update(ctx, t["id"], d["doc_id"], {"status": "rejected", "reject_reason": str(reason).strip()})
        self._resolve_pending(ctx, d)
        self._audit(ctx, t["id"], "invoice_rejected", json.dumps({"doc_id": d["doc_id"], "reason": reason}))
        return {"ok": True, "status": "rejected", "doc_id": d["doc_id"]}

    # ---------- Invoice Controlling: per-line changes and decisions (cashflow_by_asset.md §9.5) ----------
    def _lines_by_no(self, ctx, doc_id: str) -> tuple[dict, list[dict], dict]:
        from fleet_erp.store import invoices
        d = self.doc_get(ctx, doc_id)
        lines = self.invoice_lines(ctx, doc_id)
        return d, lines, {invoices.line_no(ln): ln for ln in lines}

    def _set_doc_status(self, ctx, d: dict, lines: list[dict], flagged, reason: str = "") -> str:
        from fleet_erp.store import invoices
        status = invoices.doc_status(lines, flagged)
        fields = {"status": status}
        if status in schema.APPROVED_STATUSES:
            fields.update({"approved_by": ctx.user_id, "approved_at": _now()})
        if reason:
            fields["reject_reason"] = reason
        t = self._db_tenant(ctx)
        self._doc_update(ctx, t["id"], d["doc_id"], fields)
        if status != "pending_approval":
            self._resolve_pending(ctx, d)
        return status

    def update_invoice_lines(self, ctx, doc_id: str, changes: list[dict], flagged=None) -> dict:
        """Change some lines of one invoice (by Line_No; the others untouched), e.g. the user assigns
        an unmatched line to a rate. Approved lines cannot change. The invoice status is re-derived."""
        from fleet_erp.store import invoices
        d, lines, by_no = self._lines_by_no(ctx, doc_id)
        upd = []
        for ch in changes:
            n = invoices.line_no(ch)
            ln = by_no.get(n)
            if ln is None:
                raise NotFound(f"Line {n} not found on this invoice.")
            if invoices.line_state(ln) == "approved":
                raise Conflict(f"Line {n} is already approved.")
            upd.append({**ln, **ch})
        if not upd:
            raise BadRequest("No lines to change.")
        self.upsert_records(ctx, {"Invoice_Lines": upd}, action="invoice_lines_assigned")
        new = {invoices.line_no(u): u for u in upd}
        lines = [new.get(invoices.line_no(ln), ln) for ln in lines]
        status = self._set_doc_status(ctx, d, lines, flagged)
        return {"ok": True, "doc_id": d["doc_id"], "status": status, "lines": upd}

    def decide_invoice_lines(self, ctx, doc_id: str, line_nos, decision: str, reason: str = "",
                             flagged=None, apply: bool = True, duplicates: dict | None = None,
                             replaces: dict | None = None, holds: dict | None = None,
                             notes: dict | None = None, confirmed: dict | None = None) -> dict:
        """Approve / reject some lines (``line_nos``) or the whole invoice (``"all"``: every pending
        assigned line on approve, every pending line on reject). Approve: Approved = TRUE and the MR
        lines posted to MR_Ledger exactly as ``approve_invoice`` does (utilisation is NEVER changed).
        Reject: Approved = FALSE, Notes "Rejected: <reason>", nothing posted. ``flagged`` = Line_No
        values whose grid cell is flagged (status approved_with_difference).

        Several documents for one item and period (plan §8): ``duplicates`` = {Line_No: "why"} of this
        invoice's lines flagged as a possible duplicate — they are decided only with approve_additional
        (counted as well, Additional = TRUE) or reject_duplicate (Rejected: duplicate …); a plain approve
        refuses them (409) and "all" leaves them pending. ``replaces`` = {Line_No: [(doc_id, line_no)]}:
        approving the line rejects the earlier invoice line(s) it replaces ("Rejected: replaced by …")
        and, if they were approved, posts the MR_Ledger rows that take theirs back.

        ``holds`` = {Line_No: {"message", "checks"}}: lines whose checks stop this approval (claim over the
        limit, currency, implausible assignment) — "all" leaves them pending (listed in ``skipped``), a
        named line is refused (409). ``notes`` = {Line_No: Decision_Note}, ``confirmed`` = {Line_No:
        "check ids"} stored on the approved lines. ``reopen`` (reason required): approved lines go back
        to pending and the MR_Ledger rows they posted are taken back ("<ref> reopened")."""
        from fleet_erp.store import invoices
        decision = str(decision or "").strip().lower()
        if decision not in ("approve", "reject", "approve_additional", "reject_duplicate", "reopen"):
            raise BadRequest("decision must be approve, reject, approve_additional, reject_duplicate or reopen.")
        holds = {invoices._s(k): v for k, v in (holds or {}).items()}
        notes = {invoices._s(k): v for k, v in (notes or {}).items()}
        confirmed = {invoices._s(k): v for k, v in (confirmed or {}).items()}
        dups = {invoices._s(k): v for k, v in (duplicates or {}).items()}
        dup_mode = decision in ("approve_additional", "reject_duplicate")
        reason = str(reason or "").strip()
        if decision == "reject_duplicate" and not reason:
            reason = "duplicate"
        if decision == "reject" and not reason:
            raise BadRequest("A reason is required to reject.")
        if decision == "reopen" and not reason:
            raise BadRequest("A reason is required to reopen a line.")
        d, lines, by_no = self._lines_by_no(ctx, doc_id)
        if not lines:
            raise Invalid("The invoice has no lines: read it or enter its lines first.")
        if decision == "reopen":
            return self._reopen_lines(ctx, d, lines, by_no, line_nos, reason, flagged, apply)
        skipped = []
        if line_nos is None or (isinstance(line_nos, str) and line_nos.strip().lower() == "all"):
            sel = [ln for ln in lines if invoices.needs_decision(ln) and invoices.line_state(ln) == "pending"
                   and (decision == "reject" or invoices.is_assigned(ln))
                   and (decision == "reject" or (invoices.line_no(ln) in dups) == dup_mode)]
            if decision != "reject":
                skipped = [{"line_no": invoices.line_no(ln), **holds[invoices.line_no(ln)]} for ln in sel
                           if invoices.line_no(ln) in holds]
                sel = [ln for ln in sel if invoices.line_no(ln) not in holds]
        else:
            if not isinstance(line_nos, list) or not line_nos:
                raise BadRequest('line_nos must be a list of line numbers or "all".')
            sel = []
            for n in line_nos:
                ln = by_no.get(invoices._s(n))
                if ln is None:
                    raise NotFound(f"Line {n} not found on this invoice.")
                if invoices.line_state(ln) == "approved":
                    raise Conflict(f"Line {n} is already approved.")
                if decision in ("approve", "approve_additional") and not invoices.is_assigned(ln):
                    raise Invalid(f"Line {n} is not assigned to a rate: assign it first.", line_no=n)
                if decision == "approve" and invoices._s(n) in dups:
                    raise Conflict(f"Line {n} is a possible duplicate ({dups[invoices._s(n)]}): approve it as "
                                   "additional or reject it as a duplicate.", line_no=n)
                if dup_mode and invoices._s(n) not in dups:
                    raise Invalid(f"Line {n} is not flagged as a possible duplicate.", line_no=n)
                if decision in ("approve", "approve_additional") and invoices._s(n) in holds:
                    h = holds[invoices._s(n)]
                    raise Conflict(h.get("message") or f"Line {n} needs a confirmation.", line_no=invoices._s(n),
                                   checks=h.get("checks") or [])
                if ln not in sel:
                    sel.append(ln)
        if not sel:
            if skipped:
                raise Conflict(f"{len(skipped)} line{'' if len(skipped) == 1 else 's'} need{'s' if len(skipped) == 1 else ''} "
                               "a decision one by one: " + "; ".join(f"line {x['line_no']}: {x.get('message')}"
                                                                     for x in skipped), skipped=skipped)
            raise Invalid("No pending lines to decide.")
        wb = self.load_workbook(ctx)
        approve = decision in ("approve", "approve_additional")
        other: dict[str, list] = {}                       # replaced lines of earlier invoices, by doc
        if approve:
            upd = [{**ln, "Approved": True, **({"Additional": True} if decision == "approve_additional" else {}),
                    "Notes": None if invoices.line_state(ln) == "rejected" else ln.get("Notes"),
                    **({"Decision_Note": notes[invoices.line_no(ln)]} if invoices.line_no(ln) in notes else {}),
                    **({"Confirmed": confirmed[invoices.line_no(ln)]} if invoices.line_no(ln) in confirmed else {})}
                   for ln in sel]
            ledger = invoices.approval_ledger_rows(upd, wb)
            by = invoices._s(d.get("invoice_no")) or d["doc_id"]
            for u in upd:
                for odid, ono in (replaces or {}).get(invoices.line_no(u), []):
                    if odid == d["doc_id"]:
                        continue
                    if odid not in other:
                        other[odid] = self._lines_by_no(ctx, odid)
                    old = other[odid][2].get(invoices._s(ono))
                    if old is None or invoices.line_state(old) == "rejected":
                        continue
                    if invoices.line_state(old) == "approved":
                        ledger += invoices.reversal_rows(invoices.approval_ledger_rows([old], wb), by)
                    other[odid][2][invoices._s(ono)] = {**old, "Approved": False,
                                                        "Notes": f"{invoices.REJECTED_PREFIX} replaced by {by}"}
        else:
            why = {n: dups.get(invoices.line_no(ln)) for ln in sel for n in [invoices.line_no(ln)]}
            upd = [{**ln, "Approved": False,
                    "Notes": f"{invoices.REJECTED_PREFIX} {reason}"
                             + (f" ({why[invoices.line_no(ln)]})" if decision == "reject_duplicate"
                                and why.get(invoices.line_no(ln)) else "")} for ln in sel]
            ledger = []
        replaced = [ln for _d, _l, by_no in other.values() for ln in by_no.values()
                    if invoices._s(ln.get("Notes")).startswith(f"{invoices.REJECTED_PREFIX} replaced by")
                    and ln not in _l]
        if ledger:
            led_df = wb.get("MR_Ledger")
            existing = led_df.to_dict("records") if led_df is not None and not led_df.empty else []
            ledger = invoices.unique_refs(ledger, existing)
        records = {"Invoice_Lines": upd + replaced}
        if ledger:
            records["MR_Ledger"] = ledger
        base_out = {"doc_id": d["doc_id"], "decision": decision,
                    "replaced": [{"doc_id": ln.get("Doc_ID"), "line_no": invoices.line_no(ln)} for ln in replaced],
                    "line_nos": [invoices.line_no(u) for u in upd], "ledger": invoices.ledger_view(ledger),
                    "ledger_rows": ledger, "balances": invoices.balances(ledger, wb), "skipped": skipped}
        if not apply:
            res = self.upsert_records(ctx, records, dry_run=True)
            return {**base_out, "changes": res["changes"], "applied": False}
        res = self.upsert_records(ctx, records, action="invoice_lines_" + ("approved" if approve else "rejected"))
        new = {invoices.line_no(u): u for u in upd}
        lines = [new.get(invoices.line_no(ln), ln) for ln in lines]
        status = self._set_doc_status(ctx, d, lines, flagged, reason if not approve else "")
        for odid, (od, _l, by_no) in other.items():
            self._set_doc_status(ctx, od, list(by_no.values()), None, "")
        flagged_ok = [invoices.line_no(ln) for ln in lines if invoices.line_state(ln) == "approved"
                      and invoices.line_no(ln) in {str(x) for x in (flagged or ())}]
        # one notice per invoice: "approved with N differences" only once the invoice is decided
        if approve and flagged_ok and status in schema.APPROVED_STATUSES:      # stays flagged — never auto-cleared
            self.notify(ctx, {"id": f"invoice_difference:{d['doc_id']}", "kind": "invoice_difference",
                              "severity": "warning", "lease_id": d.get("lease_id"),
                              "asset_id": d.get("asset_id"), "doc_id": d["doc_id"],
                              "title": f"Invoice {d.get('invoice_no') or d.get('file_name')} approved "
                                       f"with {len(flagged_ok)} difference(s)",
                              "message": "Flagged line(s): " + ", ".join(flagged_ok)})
        return {**base_out, "changes": res["changes"], "applied": True, "status": status}

    def _reopen_lines(self, ctx, d, lines, by_no, line_nos, reason, flagged, apply) -> dict:
        from fleet_erp.store import invoices
        if line_nos is None or (isinstance(line_nos, str) and line_nos.strip().lower() == "all"):
            sel = [ln for ln in lines if invoices.line_state(ln) == "approved"]
        else:
            if not isinstance(line_nos, list) or not line_nos:
                raise BadRequest('line_nos must be a list of line numbers or "all".')
            sel = []
            for n in line_nos:
                ln = by_no.get(invoices._s(n))
                if ln is None:
                    raise NotFound(f"Line {n} not found on this invoice.")
                if invoices.line_state(ln) != "approved":
                    raise Conflict(f"Line {n} is not approved: only an approved line can be reopened.", line_no=n)
                if ln not in sel:
                    sel.append(ln)
        if not sel:
            raise Invalid("No approved lines to reopen.")
        wb = self.load_workbook(ctx)
        led_df = wb.get("MR_Ledger")
        existing = led_df.to_dict("records") if led_df is not None and not led_df.empty else []
        ledger = []
        for ln in sel:
            ledger += invoices.reversal_rows(invoices.posted_rows(ln, existing), reason, "reopened")
        ledger = invoices.unique_refs(ledger, existing)
        upd = [{**ln, "Approved": False, "Additional": None, "Confirmed": None,
                "Decision_Note": f"Reopened: {reason}"} for ln in sel]
        records = {"Invoice_Lines": upd}
        if ledger:
            records["MR_Ledger"] = ledger
        base_out = {"doc_id": d["doc_id"], "decision": "reopen", "replaced": [],
                    "line_nos": [invoices.line_no(u) for u in upd], "ledger": invoices.ledger_view(ledger),
                    "ledger_rows": ledger, "balances": invoices.balances(ledger, wb), "skipped": []}
        if not apply:
            res = self.upsert_records(ctx, records, dry_run=True)
            return {**base_out, "changes": res["changes"], "applied": False}
        res = self.upsert_records(ctx, records, action="invoice_lines_reopened")
        new = {invoices.line_no(u): u for u in upd}
        lines = [new.get(invoices.line_no(ln), ln) for ln in lines]
        status = self._set_doc_status(ctx, d, lines, flagged)
        t = self._db_tenant(ctx)
        if status == "pending_approval":           # back on the bell as the invoice to review
            d2 = self.doc_get(ctx, d["doc_id"])
            self.notify(ctx, {"id": f"invoice_pending_approval:{d['doc_id']}", "kind": "invoice_pending_approval",
                              "severity": "info", "lease_id": d2.get("lease_id"), "asset_id": d2.get("asset_id"),
                              "doc_id": d["doc_id"],
                              "title": f"Invoice {d2.get('invoice_no') or d2.get('file_name')} waiting for approval",
                              "message": f"{len(upd)} line(s) reopened: {reason}"})
            nid = f"invoice_difference:{d['doc_id']}"
            if any(n["id"] == nid for n in self._notif_list(ctx, t["id"])):
                self._notif_update(ctx, t["id"], nid, {"dismissed_at": _now()})
        self._audit(ctx, t["id"], "invoice_lines_reopened",
                    json.dumps({"doc_id": d["doc_id"], "line_nos": base_out["line_nos"], "reason": reason}))
        return {**base_out, "changes": res["changes"], "applied": True, "status": status}

    def replace_invoice_line(self, ctx, doc_id: str, line_no, new_lines: list[dict], flagged=None) -> dict:
        """Split (P2-2): one pending line of an invoice is replaced by ``new_lines`` (its parts); the
        invoice status is re-derived."""
        from fleet_erp.store import invoices
        d, lines, by_no = self._lines_by_no(ctx, doc_id)
        n = invoices._s(line_no)
        ln = by_no.get(n)
        if ln is None:
            raise NotFound(f"Line {n} not found on this invoice.")
        if invoices.line_state(ln) == "approved":
            raise Conflict(f"Line {n} is already approved: reopen it before splitting.")
        taken = set(by_no) - {n}
        for x in new_lines:
            if invoices.line_no(x) in taken:
                raise Invalid(f"Line {invoices.line_no(x)} already exists on this invoice.")

        def mutate(sp_, rows, cols):
            dels = [k for k, r in rows.items() if canon(r["data"].get("Doc_ID")) == d["doc_id"]
                    and invoices._s(r["data"].get("Line_No")) == n]
            cols = cols + [c for c in schema.INVOICE_LINE_COLUMNS if c not in cols]
            no = max([r["row_no"] for r in rows.values()] + [-1]) + 1
            ups = []
            for i, line in enumerate(new_lines):
                vals = {c: line.get(c) for c in schema.INVOICE_LINE_COLUMNS if c in line}
                vals["Doc_ID"] = d["doc_id"]
                vals["Approved"] = False
                r, cols = self._build_row(sp_, {k: rows[k] for k in rows}, cols, vals, None, no + i)
                ups.append(r)
            return ups, [k for k in dels if k not in {u["key"] for u in ups}], cols
        out = self._edit(ctx, "Invoice_Lines", mutate)
        lines = [x for x in lines if invoices.line_no(x) != n] + [dict(x, Doc_ID=d["doc_id"]) for x in new_lines]
        status = self._set_doc_status(ctx, d, lines, flagged)
        return {**out, "ok": True, "doc_id": d["doc_id"], "status": status}

    # ---------- notifications ----------
    def notifications(self, ctx) -> list[dict]:
        t = self.tenant(ctx)
        if not t or not t.get("last_updated_at"):
            return []
        return self._notif_list(ctx, t["id"])

    def notify(self, ctx, n: dict) -> None:
        t = self._db_tenant(ctx)
        n = {**n, "created_at": n.get("created_at") or _now()}
        existing = {x["id"]: x for x in self._notif_list(ctx, t["id"])}
        if n["id"] in existing:      # keep read/dismissed state of a re-issued notification
            n = {**n, "created_at": existing[n["id"]]["created_at"],
                 "read_at": existing[n["id"]].get("read_at"),
                 "dismissed_at": existing[n["id"]].get("dismissed_at") if n.get("kind") != "invoice_pending_approval" else None}
        self._notif_upsert(ctx, t["id"], n)

    def notification_mark(self, ctx, nid: str, what: str, computed: dict | None = None) -> dict:
        """Mark read / dismissed. A computed (not yet stored) notification is stored first."""
        t = self._db_tenant(ctx)
        cur = {x["id"]: x for x in self._notif_list(ctx, t["id"])}
        if nid not in cur:
            if computed is None:
                raise NotFound("Notification not found.")
            self._notif_upsert(ctx, t["id"], {**{c: computed.get(c) for c in NOTIF_COLS},
                                              "created_at": computed.get("created_at") or _now()})
        self._notif_update(ctx, t["id"], nid, {f"{what}_at": _now()})
        return next(x for x in self._notif_list(ctx, t["id"]) if x["id"] == nid)
