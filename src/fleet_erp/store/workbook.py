"""
Workbook <-> rows conversion shared by every store backend.

A *workbook* is ``{sheet: DataFrame}`` — the same thing the loader builds from an
Excel file. A stored *row* is ``{"key": tuple[str, ...], "row_no": int, "data": dict}``
where ``data`` holds JSON-safe cells (see ``encode_cell``) so that a database round
trip gives back exactly the original cell values and types.
"""
from __future__ import annotations

import datetime as _dt
import io
import math
from typing import Any, Iterable

import numpy as np
import pandas as pd

from fleet_erp.store import schema

_DT = "$dt"      # marker for a date/datetime cell inside JSON


# ───────────────────────── cells ─────────────────────────
def is_blank(v) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    if isinstance(v, str) and v.strip() == "":
        return True
    try:
        return bool(pd.isna(v)) if not isinstance(v, (list, dict, tuple)) else False
    except (TypeError, ValueError):
        return False


def encode_cell(v) -> Any:
    """Python/pandas cell → JSON-safe value (lossless for the types Excel produces)."""
    if isinstance(v, dict) and _DT in v:
        return v
    if v is None:
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else f
    if isinstance(v, (pd.Timestamp, _dt.datetime, np.datetime64)):
        t = pd.Timestamp(v)
        return None if pd.isna(t) else {_DT: t.isoformat()}
    if isinstance(v, _dt.date):
        return {_DT: pd.Timestamp(v).isoformat()}
    if isinstance(v, _dt.time):
        return v.isoformat()
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return str(v)


def decode_cell(v) -> Any:
    if isinstance(v, dict) and _DT in v:
        return pd.Timestamp(v[_DT])
    return v


def plain_cell(v) -> Any:
    """Decoded cell → plain JSON for API clients (dates as YYYY-MM-DD)."""
    v = decode_cell(v)
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d") if v == v.normalize() else v.isoformat()
    return v


def canon(v) -> str:
    """Canonical text of a cell, used for keys and for 'same value?' comparisons."""
    v = decode_cell(v)
    if is_blank(v):
        return ""
    if isinstance(v, (bool, np.bool_)):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (pd.Timestamp, _dt.datetime, _dt.date, np.datetime64)):
        t = pd.Timestamp(v)
        return t.strftime("%Y-%m-%d") if t == t.normalize() else t.isoformat()
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        f = float(v)
        return str(int(f)) if f.is_integer() else format(f, ".12g")
    s = str(v).strip()
    # numeric text compares like the number ("2024" == 2024.0)
    try:
        f = float(s)
        if not math.isnan(f) and not math.isinf(f) and s.lower() not in ("nan", "inf", "infinity"):
            return str(int(f)) if f.is_integer() else format(f, ".12g")
    except ValueError:
        pass
    if len(s) >= 10 and s[4:5] == "-" and s[7:8] == "-":      # ISO date text == date cell
        t = pd.to_datetime(s, errors="coerce")
        if not pd.isna(t):
            return t.strftime("%Y-%m-%d") if t == t.normalize() else t.isoformat()
    return s


def same(a, b) -> bool:
    return canon(a) == canon(b)


# ───────────────────────── keys ─────────────────────────
def row_key(spec: schema.SheetSpec, data: dict, position: int) -> tuple[str, ...]:
    if spec.by_position:
        return (str(position),)
    return tuple(canon(data.get(k)) for k in spec.keys)


def key_str(key: Iterable[str]) -> str:
    return "|".join(key)


def key_dict(spec: schema.SheetSpec, key: tuple[str, ...]) -> dict:
    return dict(zip(spec.keys, key))


def normalize_key(spec: schema.SheetSpec, key) -> tuple[str, ...] | None:
    """Accept a key as tuple/list, {col: value} dict or 'a | b' string."""
    if isinstance(key, dict):
        return tuple(canon(key.get(k)) for k in spec.keys)
    if isinstance(key, (list, tuple)):
        if len(key) != len(spec.keys):
            return None
        return tuple(canon(v) for v in key)
    if isinstance(key, str):
        parts = [p.strip() for p in key.split("|")] if len(spec.keys) > 1 else [key]
        if len(parts) != len(spec.keys):
            return None
        return tuple(canon(p) for p in parts)
    return None


# ───────────────────────── Excel ─────────────────────────
def _norm_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Same normalisation as the ingestion loader (stripped headers + text cells)."""
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    for c in df.columns:
        if df[c].dtype == object or str(df[c].dtype) in ("str", "string"):
            df[c] = df[c].map(lambda v: v.strip() if isinstance(v, str) else v)
    return df


def read_workbook(raw: bytes) -> tuple[dict[str, pd.DataFrame], list[str]]:
    """Excel bytes → ({stored sheet: DataFrame}, [ignored sheet names]).
    Unlike the engine loader this keeps ``_Lists`` (it is a stored table)."""
    xl = pd.ExcelFile(io.BytesIO(raw))
    out: dict[str, pd.DataFrame] = {}
    ignored: list[str] = []
    for name in xl.sheet_names:
        sp = schema.spec(name)
        if sp is None:
            ignored.append(name)
            continue
        out[sp.name] = _norm_frame(pd.read_excel(xl, name))
    return out, ignored


def frame_to_rows(spec: schema.SheetSpec, df: pd.DataFrame) -> list[dict]:
    cols = [str(c) for c in df.columns]
    rows = []
    for i, rec in enumerate(df.itertuples(index=False, name=None)):
        data = {c: encode_cell(v) for c, v in zip(cols, rec)}
        if all(v is None for v in data.values()):
            continue                                   # fully blank Excel row
        rows.append({"key": row_key(spec, data, i), "row_no": i, "data": data})
    return rows


def rows_to_frame(columns: list[str], rows: list[dict]) -> pd.DataFrame:
    rows = sorted(rows, key=lambda r: r["row_no"])
    recs = [[decode_cell(r["data"].get(c)) for c in columns] for r in rows]
    return pd.DataFrame(recs, columns=list(columns))


def write_workbook(sheets: list[tuple[str, pd.DataFrame]]) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter",
                        datetime_format="yyyy-mm-dd", date_format="yyyy-mm-dd") as w:
        for name, df in sheets:
            df.to_excel(w, sheet_name=name[:31], index=False)
    return buf.getvalue()
