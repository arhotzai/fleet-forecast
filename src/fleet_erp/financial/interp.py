"""
Pure interpolation + escalation helpers for the financial layer.

Rule (plan principle 4): interpolate only INSIDE a table. Outside a table's range the
nearest edge value is used (clamp). Nothing is ever extrapolated.

Tables are lists of dicts (or a DataFrame) with lower-case or sheet-style keys:
``ratio``, ``derate``, ``derate_to``, ``rate``.
"""

from __future__ import annotations

import math

import pandas as pd


def _f(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def _rows(table) -> list[dict]:
    """Normalise a rate table to [{'ratio','derate','derate_to','rate'}] (floats/None)."""
    if table is None:
        return []
    if isinstance(table, pd.DataFrame):
        table = table.to_dict("records")
    out = []
    for r in table:
        low = {str(k).strip().lower(): v for k, v in dict(r).items()}
        row = {k: _f(low.get(k)) for k in ("ratio", "derate", "derate_to", "rate")}
        if row["rate"] is not None:
            out.append(row)
    return out


def interp_1d(points, x: float) -> float:
    """Linear interpolation through (x, y) points; clamps to the edge values outside."""
    pts = sorted((float(a), float(b)) for a, b in points)
    if not pts:
        raise ValueError("interp_1d: no points")
    # collapse duplicate x (keep the last value given)
    dedup: dict[float, float] = {}
    for a, b in pts:
        dedup[a] = b
    pts = sorted(dedup.items())
    if x is None or (isinstance(x, float) and math.isnan(x)):
        x = pts[0][0]
    if x <= pts[0][0]:
        return pts[0][1]
    if x >= pts[-1][0]:
        return pts[-1][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            if x1 == x0:
                return y1
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]  # unreachable


def step_1d(points, x: float) -> float:
    """From–to bands given by their lower bounds: the value of the band [xᵢ, xᵢ₊₁) holding x
    (no interpolation). Below the first bound → first band; above the last → last band."""
    pts = sorted({float(a): float(b) for a, b in points}.items())
    if not pts:
        raise ValueError("step_1d: no points")
    if x is None or (isinstance(x, float) and math.isnan(x)) or x <= pts[0][0]:
        return pts[0][1]
    out = pts[0][1]
    for a, b in pts:
        if a <= x:
            out = b
    return out


def _lookup(ratio_mode: str | None):
    """FH/FC ratio axis: 'interpolate' (points, default) or 'bands' (from–to, no interpolation)."""
    return step_1d if str(ratio_mode or "").strip().lower() in ("bands", "band", "step", "from_to") else interp_1d


def lowest_derate(table) -> float | None:
    ds = [r["derate"] for r in _rows(table) if r["derate"] is not None]
    return min(ds) if ds else None


def lowest_ratio(table) -> float | None:
    rs = [r["ratio"] for r in _rows(table) if r["ratio"] is not None]
    return min(rs) if rs else None


def rate_ratio_curve(table, ratio: float, ratio_mode: str | None = None) -> float:
    """1-D: rate as a function of the FH:FC ratio (points interpolated, or from–to bands)."""
    rows = [r for r in _rows(table) if r["ratio"] is not None]
    return _lookup(ratio_mode)([(r["ratio"], r["rate"]) for r in rows], ratio)


def rate_derate_bands(table, ratio: float, derate: float, ratio_mode: str | None = None) -> float:
    """Pick the derate band [Derate, Derate_To) containing ``derate`` (the top band's
    upper bound is inclusive; below the lowest band → lowest band, above the highest →
    highest band), then interpolate the ratio within that band."""
    rows = [r for r in _rows(table) if r["ratio"] is not None]
    if not rows:
        raise ValueError("rate_derate_bands: empty table")
    bands = sorted({(r["derate"] if r["derate"] is not None else -math.inf,
                     r["derate_to"] if r["derate_to"] is not None else math.inf)
                    for r in rows})
    d = derate if derate is not None and not (isinstance(derate, float) and math.isnan(derate)) else bands[0][0]
    chosen = None
    for i, (lo, hi) in enumerate(bands):
        last = i == len(bands) - 1
        if lo <= d < hi or (last and lo <= d <= hi):
            chosen = (lo, hi)
            break
    if chosen is None:
        if d < bands[0][0]:
            chosen = bands[0]
        elif d >= bands[-1][1]:
            chosen = bands[-1]
        else:   # in a gap between bands → band with the nearest bound (ties → lower band)
            best = None
            for lo, hi in bands:
                dist = min(abs(d - lo), abs(d - hi))
                if best is None or dist < best[0] - 1e-12:
                    best = (dist, (lo, hi))
            chosen = best[1]
    lo, hi = chosen
    sel = [r for r in rows
           if (r["derate"] if r["derate"] is not None else -math.inf) == lo
           and (r["derate_to"] if r["derate_to"] is not None else math.inf) == hi]
    return _lookup(ratio_mode)([(r["ratio"], r["rate"]) for r in sel], ratio)


def rate_derate_points(table, ratio: float, derate: float, ratio_mode: str | None = None) -> float:
    """Bilinear: interpolate the ratio within each derate column, then across derate.
    Both axes clamp at the table edges."""
    rows = [r for r in _rows(table) if r["ratio"] is not None and r["derate"] is not None]
    if not rows:
        raise ValueError("rate_derate_points: empty table")
    cols: dict[float, list[tuple[float, float]]] = {}
    for r in rows:
        cols.setdefault(r["derate"], []).append((r["ratio"], r["rate"]))
    per_derate = [(d, _lookup(ratio_mode)(pts, ratio)) for d, pts in cols.items()]
    return interp_1d(per_derate, derate)


def _ts(v):
    t = pd.to_datetime(v, errors="coerce")
    return None if pd.isna(t) else pd.Timestamp(t).normalize()


# Escalation_Frequency (SCHEMA §0.1): months between escalation dates; 0 = Once; None = no escalation.
FREQUENCY_MONTHS = {"ANNUAL": 12, "SEMI-ANNUAL": 6, "SEMI_ANNUAL": 6, "SEMIANNUAL": 6, "QUARTERLY": 3,
                    "MONTHLY": 1, "ONCE": 0, "NONE": None}


def frequency_months(freq) -> int | None:
    """Months between escalations for an Escalation_Frequency value (blank → Annual = 12)."""
    f = str(freq or "").strip().upper().replace(" ", "-")
    if f in ("", "NAN"):
        return 12
    return FREQUENCY_MONTHS.get(f, 12)


def escalation_dates(escalation_date, frequency=None, until=None, limit: int = 2000) -> list:
    """Escalation dates D₀ = escalation_date, then every frequency step up to ``until``."""
    esc = _ts(escalation_date)
    step = frequency_months(frequency)
    if esc is None or step is None:
        return []
    if step == 0:
        return [esc] if until is None or esc <= _ts(until) else []
    out, n, end = [], 0, _ts(until)
    while n < limit:
        d = esc + pd.DateOffset(months=step * n)
        if end is not None and d > end:
            break
        out.append(d)
        n += 1
    return out


def escalation_count(rate_start, escalation_date, month, frequency=None) -> int:
    """Number of escalation dates (escalation_date, then every ``frequency`` step — Annual when
    blank) that fall strictly after ``rate_start`` and on/before ``month`` (a date; the engine
    passes the first day of the month, so an escalation applies from the first month that
    starts on or after it)."""
    m = _ts(month)
    if m is None:
        return 0
    start = _ts(rate_start)
    return sum(1 for d in escalation_dates(escalation_date, frequency, m) if start is None or d > start)


def escalation_schedule(params) -> dict[int, float]:
    """Per-year escalation % from Params ``escalation_schedule``: {"2027": 4.2} = the % applied at
    escalation dates in 2027 only; {"2028+": 3.0} = from 2028 onward (until a later "YYYY+" or a
    single-year entry). Years not covered use Escalation_Pct."""
    raw = (params or {}).get("escalation_schedule") if isinstance(params, dict) else None
    single: dict[int, float] = {}
    onward: dict[int, float] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            key = str(k).strip()
            try:
                y, f = int(key[:4]), _f(str(v).replace(",", ".") if isinstance(v, str) else v)
            except ValueError:
                continue
            if f is None:
                continue
            (onward if key.endswith("+") else single)[y] = f
    out: dict[int, float] = {}
    starts = sorted(onward)
    for i, y0 in enumerate(starts):
        y1 = starts[i + 1] if i + 1 < len(starts) else 2101
        for y in range(y0, y1):
            out[y] = onward[y0]
    out.update(single)
    return out


def escalate(rate: float, rate_start, escalation_date, pct: float, month, frequency=None,
             schedule: dict[int, float] | None = None) -> float:
    """rate × (1 + pct/100)^k, k = escalation dates passed since ``rate_start``
    (docs/finance/escalation.md). ``pct`` is the percentage applied at EACH escalation date
    (3 = 3 %; with Annual frequency = % per year); blank/0 → unchanged. Blank escalation_date →
    rate_start + one frequency step (a year for Annual / Once). ``frequency`` =
    Escalation_Frequency (Annual default, Semi-annual, Quarterly, Monthly, Once, None)."""
    p = _f(pct)
    if rate is None or (not p and not schedule):
        return rate
    step = frequency_months(frequency)
    if step is None:
        return rate
    if _ts(escalation_date) is None:      # blank → first step after Rate_Start_Date
        st = _ts(rate_start)
        if st is None:
            return rate
        escalation_date = st + pd.DateOffset(months=step or 12)
    if schedule:       # per-year %: each escalation date uses its year's %, else the default
        m, start = _ts(month), _ts(rate_start)
        if m is None:
            return rate
        f = 1.0
        for d in escalation_dates(escalation_date, frequency, m):
            if start is None or d > start:
                f *= 1.0 + schedule.get(d.year, p or 0.0) / 100.0
        return rate * f
    k = escalation_count(rate_start, escalation_date, month, frequency)
    return rate * (1.0 + p / 100.0) ** k
