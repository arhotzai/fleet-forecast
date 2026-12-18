"""
Accounting close and invoice reminders (docs/finance/CASHFLOW_INVOICE_PLAN.md §5.4, §6).

* ``close_date(month, ds)`` — the close of month M: the Accounting_Calendar row of M (Month YYYY-MM,
  Close_Date) when there is one, else working day ``Close_Working_Day`` (Config, default 5) of M+1;
  Saturdays and Sundays are not working days.
* ``month_closing_next(today, ds)`` — the earliest month whose close date is today or later.
* ``invoice_notifications(ds, fin_lines, invoice_lines, today, days)`` — bell items:
  ``invoice_not_received`` per lease + category + month (month ended within ``days``, an estimate,
  no invoice line) and ``month_close_due`` from ``Close_Reminder_Working_Days`` (default 3) working
  days before the close date up to the close date (counts of not received and to review).
* ``close_estimates(ds, proj, month, invoice_lines, docs)`` — every rent / maintenance reserve /
  claim figure of the month without an approved invoice, across all leases.

User-facing words: Estimate, Not received, To review (never the cash-flow term for reserve build-up).
Pure; never raises on absent finance data.
"""
from __future__ import annotations

import io

import pandas as pd

from fleet_erp.financial import invoice_control as ic
from fleet_erp.store import invoices as inv

_s, _num = ic._s, ic._num
CATEGORY_LABEL = {"rent": "Rent", "maintenance": "Maintenance reserves", "claims": "Maintenance claims"}
STATUS_LABEL = {"not_received": "Not received", "to_review": "To review",
                "approved_with_difference": "Approved with difference"}
_TYPE_CATEGORY = {"RENT": "rent", "RENT_REDUCTION": "rent", "MR_ACCRUAL": "maintenance", "GAP": "maintenance",
                  "MR_CLAIM": "claims"}


def _config(ds, name: str, default: int) -> int:
    for r in ic._sheet(ds, "Config") if ds is not None else []:
        if _s(r.get("Setting")).lower() == name.lower():
            v = _num(r.get("Value"))
            if v is not None and v >= 0:
                return int(v)
    return default


def close_working_day(ds) -> int:
    return max(1, _config(ds, "Close_Working_Day", 5))


def reminder_working_days(ds) -> int:
    return _config(ds, "Close_Reminder_Working_Days", 3)


def calendar(ds) -> dict[str, pd.Timestamp]:
    """Accounting_Calendar overrides {YYYY-MM: close date}."""
    out = {}
    for r in ic._sheet(ds, "Accounting_Calendar") if ds is not None else []:
        m = ic._ms(_s(r.get("Month"))[:10]) if _s(r.get("Month")) else None
        d = pd.to_datetime(r.get("Close_Date"), errors="coerce")
        if m is not None and not pd.isna(d):
            out[f"{m:%Y-%m}"] = pd.Timestamp(d).normalize()
    return out


def _working_day(month_start: pd.Timestamp, n: int) -> pd.Timestamp:
    d, k = month_start, 0
    while True:
        if d.weekday() < 5:
            k += 1
            if k == n:
                return d
        d += pd.Timedelta(days=1)


def close_date(month, ds=None, cal: dict | None = None) -> pd.Timestamp | None:
    m = ic._ms(month)
    if m is None:
        return None
    cal = calendar(ds) if cal is None else cal
    if f"{m:%Y-%m}" in cal:
        return cal[f"{m:%Y-%m}"]
    return _working_day(m + pd.offsets.MonthBegin(1), close_working_day(ds))


def minus_working_days(d: pd.Timestamp, n: int) -> pd.Timestamp:
    k = 0
    while k < n:
        d -= pd.Timedelta(days=1)
        if d.weekday() < 5:
            k += 1
    return d


def month_closing_next(today, ds=None) -> pd.Timestamp:
    """The earliest month whose close date is today or later (from two months back)."""
    t = pd.Timestamp(today).normalize()
    cal = calendar(ds)
    m = pd.Timestamp(t.year, t.month, 1) - pd.offsets.MonthBegin(2)
    for _ in range(6):
        if close_date(m, ds, cal) >= t:
            return m
        m = m + pd.offsets.MonthBegin(1)
    return m


# ───────────────────────── what is due / received ─────────────────────────

def _estimates(fin_lines) -> dict[tuple, dict]:
    """{(lease_id, category, YYYY-MM): {amount, currency, asset}} from the computed cash-flow lines."""
    out: dict[tuple, dict] = {}
    if fin_lines is None or getattr(fin_lines, "empty", True):
        return out
    for r in fin_lines.to_dict("records"):
        cat = _TYPE_CATEGORY.get(_s(r.get("type")))
        lid = _s(r.get("lease_id"))
        m = ic._ms(r.get("month"))
        if cat is None or not lid or m is None:
            continue
        e = out.setdefault((lid, cat, f"{m:%Y-%m}"), {"amount": 0.0, "currency": _s(r.get("currency")),
                                                      "asset": _s(r.get("asset_id"))})
        e["amount"] += abs(_num(r.get("amount")) or 0.0) if cat == "claims" else (_num(r.get("amount")) or 0.0)
    return {k: v for k, v in out.items() if abs(v["amount"]) >= 0.005}


def _received(invoice_lines: list[dict]) -> tuple[set, dict]:
    """(keys with any invoice line, {key: [pending lines]})."""
    got, pending = set(), {}
    for ln in invoice_lines or []:
        lid, m, cat = _s(ln.get("Lease_ID")), ic.line_month(ln), ic.line_category(ln)
        if not lid or m is None or cat is None:
            continue
        k = (lid, cat, f"{m:%Y-%m}")
        got.add(k)
        if inv.line_state(ln) == "pending" and inv.needs_decision(ln):
            pending.setdefault(k, []).append(ln)
    return got, pending


def invoice_notifications(ds, fin_lines, invoice_lines: list[dict], today=None, days: int = 90) -> list[dict]:
    t = pd.Timestamp(today).normalize() if today else pd.Timestamp.now().normalize()
    est = _estimates(fin_lines)
    got, pending = _received(invoice_lines)
    out = []
    for (lid, cat, ym), e in sorted(est.items()):
        end = (pd.Timestamp(f"{ym}-01") + pd.offsets.MonthEnd(0)).normalize()
        if end >= t or end < t - pd.Timedelta(days=days) or (lid, cat, ym) in got:
            continue
        mon = f"{pd.Timestamp(ym + '-01'):%b %Y}"
        out.append({"id": f"invoice_not_received:{lid}:{cat}:{ym}", "kind": "invoice_not_received",
                    "severity": "warning", "lease_id": lid, "asset_id": e["asset"] or None,
                    "due_date": end.strftime("%Y-%m-%d"), "doc_id": None, "category": cat, "month": f"{ym}-01",
                    "title": f"Invoice not received: {CATEGORY_LABEL[cat]} {mon} · {lid}",
                    "message": f"No {CATEGORY_LABEL[cat].lower()} invoice for {mon} "
                               f"(estimate {e['amount']:,.2f} {e['currency']})."})
    # month close reminder (§6): from N working days before the close date up to it
    m = month_closing_next(t, ds)
    cd = close_date(m, ds)
    if cd is not None and minus_working_days(cd, reminder_working_days(ds)) <= t <= cd:
        ym = f"{m:%Y-%m}"
        not_rec = sum(1 for k in est if k[2] == ym and k not in got)
        to_rev = len({_s(x.get("Doc_ID")) for k, v in pending.items() if k[2] == ym for x in v})
        if not_rec or to_rev:
            mon = f"{m:%b %Y}"
            pl = lambda n, w: f"{n} invoice{'' if n == 1 else 's'} {w}"
            parts = [pl(not_rec, "not received")] + ([pl(to_rev, "to review")] if to_rev else [])
            out.append({"id": f"month_close_due:{ym}", "kind": "month_close_due", "severity": "warning",
                        "lease_id": None, "asset_id": None, "due_date": cd.strftime("%Y-%m-%d"), "doc_id": None,
                        "title": f"Month close {mon} on {cd.day} {cd:%b %Y}: {parts[0]}",
                        "message": "; ".join(parts) + ".", "month": f"{ym}-01", "close_date": cd.strftime("%Y-%m-%d"),
                        "not_received": not_rec, "to_review": to_rev})
    return out


# ───────────────────────── estimates for close (§6) ─────────────────────────

CLOSE_KEYS = ["lease_id", "asset_id", "serial", "category", "rate_label", "quantity", "quantity_unit", "rate",
              "estimate", "currency", "status", "invoiced", "difference", "doc_ids", "note"]
EXPORT_HEAD = {"lease_id": "Lease", "asset_id": "Asset", "serial": "Serial", "category": "Category",
               "rate_label": "Line", "quantity": "Quantity", "quantity_unit": "Unit", "rate": "Rate",
               "estimate": "Estimate", "currency": "Currency", "status": "Status", "invoiced": "Invoiced",
               "difference": "Difference", "note": "Basis"}


def _basis(cat: str, cell: dict, col: dict) -> str:
    if cat == "claims":
        v = cell.get("visit") or {}
        return f"claim worked out for the shop visit {v.get('visit_id') or ''}".strip()
    q, u, r = cell.get("quantity"), cell.get("quantity_unit"), cell.get("rate")
    if q is not None and r is not None:
        if u == "MONTH":
            return "rent schedule" if cat == "rent" else f"monthly rate {r:,.2f}" + (f" × {q:g}" if q != 1 else "")
        return f"{q:,.1f} {u} × {r:,.2f}"
    return "estimate"


def close_estimates(ds, proj, month, invoice_lines: list[dict], docs: dict | None = None) -> dict:
    """{month, close_date, lines: [CLOSE_KEYS…], totals: [{currency, estimate}]} — every rent /
    maintenance reserve / claim of ``month`` without an approved invoice, across all leases (approved
    with a difference listed with the difference)."""
    m = ic._ms(month)
    out = {"month": ic._ymd(m), "close_date": None, "lines": [], "totals": []}
    if ds is None or m is None:
        return out
    cd = close_date(m, ds)
    out["close_date"] = cd.strftime("%Y-%m-%d") if cd is not None else None
    from fleet_erp.financial.loader import load as load_model
    try:
        fm = load_model(ds)
    except Exception:
        return out
    rows = []
    key = ic._ymd(m)
    for l in fm.leases:
        if l["owned"] or not (l["delivery"] <= m + pd.offsets.MonthEnd(0) and l["redelivery"] >= m):
            continue
        c = ic.Control(ds, proj, l["lease_id"])
        if not c.ok:
            continue
        for cat in ic.CATEGORIES:
            g = ic.grid(c, cat, invoice_lines, docs or {}, key, key)
            cols = {x["rate_label"]: x for x in g["columns"]}
            for row in g["rows"]:
                for lab, cell in row["cells"].items():
                    st = cell["status"]
                    if st in ("approved",) or (cell["estimate"] is None and not cell["lines"]):
                        continue
                    if st == "none" and abs(cell["estimate"] or 0.0) < 0.005:
                        continue
                    status = {"to_review": "to_review", "approved_with_difference": "approved_with_difference"} \
                        .get(st, "not_received")
                    col = cols.get(lab, {})
                    note = _basis(cat, cell, col)
                    if st == "rejected":
                        note += "; invoice rejected"
                    rows.append({"lease_id": l["lease_id"], "asset_id": l["asset_id"],
                                 "serial": col.get("serial") or l["asset_id"], "category": cat, "rate_label": lab,
                                 "quantity": cell.get("quantity"), "quantity_unit": cell.get("quantity_unit"),
                                 "rate": cell.get("rate"), "estimate": cell["estimate"],
                                 "currency": col.get("currency") or l["currency"], "status": status,
                                 "invoiced": cell["invoiced"],
                                 "difference": cell["difference"] if status != "not_received" else None,
                                 "doc_ids": cell["doc_ids"], "note": note})
    tot: dict[str, float] = {}
    for r in rows:
        tot[r["currency"] or ""] = ic.fe.r2(tot.get(r["currency"] or "", 0.0) + (r["estimate"] or 0.0))
    out["lines"] = rows
    out["totals"] = [{"currency": k or None, "estimate": v} for k, v in sorted(tot.items())]
    return out


def _export_frame(res: dict) -> pd.DataFrame:
    recs = []
    for r in res["lines"]:
        x = {EXPORT_HEAD[k]: r.get(k) for k in EXPORT_HEAD}
        x["Category"] = CATEGORY_LABEL.get(r["category"], r["category"])
        x["Status"] = STATUS_LABEL.get(r["status"], r["status"])
        recs.append(x)
    return pd.DataFrame(recs, columns=list(EXPORT_HEAD.values()))


def export_csv(res: dict) -> str:
    return _export_frame(res).to_csv(index=False)


def export_xlsx(res: dict) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        _export_frame(res).to_excel(xw, sheet_name="Estimates for close", index=False)
        pd.DataFrame([{"Month": res["month"], "Close date": res["close_date"]}]
                     + [{"Month": "Total " + (t["currency"] or ""), "Close date": t["estimate"]}
                        for t in res["totals"]]).to_excel(xw, sheet_name="Summary", index=False)
    return buf.getvalue()
