"""
Consistency report for the store.

C01–C08 come from track A's ``fleet_erp.consistency`` module (imported lazily: the
store keeps working, with only its own checks, if that module is absent or fails).
The store adds:
  K01  duplicate key inside one sheet of the file          (error — cannot be stored)
  X01  same key, different value in file vs database       (conflict — pick per row)
  X02  row in database, not in file                        (info — kept)

Report item: {code, severity, sheet, key, field, file_value, db_value, message}.
"""
from __future__ import annotations

import dataclasses
import importlib
import logging

import pandas as pd

log = logging.getLogger(__name__)

_CHECK_FUNCS = ("check", "run_checks", "check_workbook", "consistency_report")
FIELDS = ("code", "severity", "sheet", "key", "field", "file_value", "db_value", "message")


def item(code, severity, sheet="", key="", field="", file_value=None, db_value=None,
         message="") -> dict:
    return {"code": code, "severity": severity, "sheet": sheet, "key": key, "field": field,
            "file_value": file_value, "db_value": db_value, "message": message}


def _normalize(x) -> dict:
    if dataclasses.is_dataclass(x):
        x = dataclasses.asdict(x)
    elif not isinstance(x, dict):
        x = {k: getattr(x, k, None) for k in FIELDS}
    out = {k: x.get(k) for k in FIELDS}
    if out["db_value"] is None and x.get("derived_value") is not None:
        out["db_value"] = x.get("derived_value")
    for k, v in x.items():
        out.setdefault(k, v)
    out["severity"] = str(out.get("severity") or "info").lower()
    for k in ("file_value", "db_value"):
        v = out.get(k)
        if isinstance(v, pd.Timestamp):
            out[k] = v.strftime("%Y-%m-%d")
        elif v is not None and not isinstance(v, (str, int, float, bool, list, dict)):
            out[k] = str(v)
    if isinstance(out.get("key"), (tuple, list)):
        out["key"] = "|".join(str(p) for p in out["key"])
    return out


def consistency_checks(workbook: dict[str, pd.DataFrame]) -> list[dict]:
    """Run track A's C01–C08 on a workbook ({sheet: DataFrame}). Never raises."""
    try:
        mod = importlib.import_module("fleet_erp.consistency")
    except Exception:            # module not there (yet) → only store checks
        return []
    fn = next((getattr(mod, n) for n in _CHECK_FUNCS if callable(getattr(mod, n, None))), None)
    if fn is None:
        return []
    from fleet_erp.ingestion.loader import Dataset
    for arg in (workbook, Dataset(sheets=dict(workbook))):
        try:
            res = fn(arg)
        except Exception as exc:  # wrong argument shape → try the next one
            err = exc
            continue
        if isinstance(res, dict) and "report" in res:
            res = res["report"]
        if isinstance(res, pd.DataFrame):
            res = res.to_dict("records")
        return [_normalize(x) for x in (res or [])]
    log.warning("consistency checks failed: %s", err)
    return [item("C00", "warning", message=f"Consistency checks could not run: {err}")]


def compare(file_wb: dict[str, pd.DataFrame], db_wb: dict[str, pd.DataFrame]) -> list[dict] | None:
    """X01/X02 report items from track A's ``compare_workbooks`` (None if unavailable —
    the caller then uses the store's own diff items)."""
    try:
        mod = importlib.import_module("fleet_erp.consistency")
        fn = getattr(mod, "compare_workbooks")
        return [_normalize(x) for x in (fn(file_wb, db_wb) or [])]
    except Exception as exc:
        log.warning("compare_workbooks unavailable: %s", exc)
        return None


def blocking(report: list[dict]) -> list[dict]:
    return [r for r in report if str(r.get("severity", "")).lower() == "error"]
