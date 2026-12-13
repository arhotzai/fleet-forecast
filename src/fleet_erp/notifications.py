"""
Notifications (docs/data-platform/SCHEMA.md §7.2) — computed on the fly, pure.

``build_notifications(workbook, cashflows, report, today, horizon_days=90)`` → list of
{id, kind, severity, lease_id, asset_id, due_date, title, message, key}.

Kinds: rent_reduction (special provision: a spare engine / APU on wing reduces the rent),
off_lease_gap, escalation_due, adjustment_due, redelivery_due, period_ending,
invoice_pending_approval, invoice_difference, consistency_error. Date-driven kinds reuse
``financial.engine.reminders`` (Escalation_Frequency aware) for [today, today + horizon].
``id`` is a stable hash of (kind, lease, due date, key), so the database layer (track B) can
store read / dismissed state against it. Never raises: a failing source is skipped.
"""

from __future__ import annotations

import hashlib

import pandas as pd

HORIZON_DAYS = 90                 # look-ahead for date-driven notifications
_SEVERITY = {"off_lease_gap": "warning", "escalation_due": "info", "adjustment_due": "info",
             "redelivery_due": "warning", "period_ending": "info", "invoice_pending_approval": "info",
             "invoice_difference": "warning", "consistency_error": "error", "rent_reduction": "warning"}
_REMINDER_KIND = {"RENT_ESCALATION": "escalation_due", "RATE_ESCALATION": "escalation_due",
                  "ADJUSTMENT": "adjustment_due", "REDELIVERY": "redelivery_due",
                  "PERIOD_END": "period_ending"}


def _id(kind, lease_id, due, key) -> str:
    raw = f"{kind}|{lease_id or ''}|{due or ''}|{key or ''}"
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def _n(kind, title, message, lease_id=None, asset_id=None, due_date=None, key=None) -> dict:
    return {"id": _id(kind, lease_id, due_date, key), "kind": kind, "severity": _SEVERITY[kind],
            "lease_id": lease_id, "asset_id": asset_id, "due_date": due_date, "title": title,
            "message": message, "key": key}


def build_notifications(workbook, cashflows=None, report=None, today=None,
                        horizon_days: int = HORIZON_DAYS) -> list[dict]:
    today = pd.Timestamp(today if today is not None else pd.Timestamp.today()).normalize()
    out: list[dict] = []
    fm = None
    try:
        from fleet_erp.financial.loader import load as load_model
        ds = workbook if hasattr(workbook, "get") and hasattr(workbook, "sheets") else _Wb(workbook)
        fm = load_model(ds)
    except Exception:
        fm = None

    if fm is not None and fm.active:
        assets = {l["lease_id"]: l["asset_id"] for l in fm.leases}
        # off-lease gaps between periods (any date: a gap is a contract fact)
        for lid, ps in fm.periods.items():
            ps = sorted(ps, key=lambda p: p["start"])
            for a, b in zip(ps, ps[1:]):
                if b["start"] > a["end"] + pd.Timedelta(days=1):
                    g0, g1 = a["end"] + pd.Timedelta(days=1), b["start"] - pd.Timedelta(days=1)
                    out.append(_n("off_lease_gap", f"{lid}: off-lease gap {g0:%Y-%m-%d} → {g1:%Y-%m-%d}",
                                  f"No period covers {g0:%Y-%m-%d} → {g1:%Y-%m-%d} (between Period "
                                  f"{a['period_no']} and {b['period_no']}): no rent and no MR accrue. "
                                  "Check whether a period is missing.",
                                  lid, assets.get(lid), g0.strftime("%Y-%m-%d"), f"P{a['period_no']}-P{b['period_no']}"))
        try:
            from fleet_erp.financial.engine import reminders
            for r in reminders(fm, today, horizon_days):
                kind = _REMINDER_KIND.get(r["kind"])
                if not kind:
                    continue
                what = {"escalation_due": "escalation", "adjustment_due": "adjustment",
                        "redelivery_due": "redelivery", "period_ending": "period end"}[kind]
                title = f"{r['lease_id']}: {what} on {r['date']}" + (f" ({r['event_id']})" if r.get("event_id") else "")
                out.append(_n(kind, title, r.get("note") or what, r["lease_id"], r.get("asset_id"), r["date"],
                              f"{r['kind']}|{r.get('event_id') or ''}|{r.get('period_no') or ''}"))
        except Exception:
            pass

    # special provision: rent reduction while a spare engine / APU is installed — active now or
    # starting within the horizon (money the contract saves: the rent invoice must show it)
    if fm is not None and fm.active:
        try:
            from fleet_erp.financial import provisions as pv
            data = pv.load(workbook if hasattr(workbook, "get") else _Wb(workbook))
            end_h = today + pd.Timedelta(days=int(horizon_days))
            for lease in fm.leases:
                for seg in pv.segments(data, lease):
                    if seg["start"] > end_h or (seg["end"] is not None and seg["end"] < today):
                        continue
                    amt = (f"{seg['percent']:g}% of the rent" if seg["basis"] == "percent" and seg["percent"] is not None
                           else f"{seg['amount']:,.2f} {lease['currency']} per month" if seg["amount"] is not None else "")
                    since = seg["start"].strftime("%Y-%m-%d")
                    until = f" until {seg['end']:%Y-%m-%d}" if seg["end"] is not None and not seg["open"] else " while it stays on wing"
                    started = seg["start"] <= today
                    out.append(_n("rent_reduction",
                                  f"{lease['asset_id']}: rent reduction {'applies since' if started else 'starts'} {since}",
                                  f"Spare {seg['unit_id']} on {seg['position'] or 'wing'} (installed {seg['installed']:%Y-%m-%d}): "
                                  f"rent is reduced by {amt}{until} — lease {lease['lease_id']}. "
                                  + ("Settled at end of lease: keep it in the redelivery settlement."
                                     if seg.get("settlement") == "end_of_lease"
                                     else "Check the lessor's rent invoice shows the reduction."),
                                  lease["lease_id"], lease["asset_id"], since,
                                  f"{seg['provision_id']}|{seg['unit_id']}|{seg['installed']:%Y-%m-%d}"))
        except Exception:
            pass

    # invoices waiting for approval (Documents metadata)
    try:
        docs = _sheet(workbook, "Documents")
        if not docs.empty:
            cols = {c.lower(): c for c in docs.columns}
            st = cols.get("status") or cols.get("extraction_status")
            for r in docs.to_dict("records"):
                s = str(r.get(st) or "").strip().lower() if st else ""
                if s == "pending_approval":
                    did = str(r.get(cols.get("doc_id", "Doc_ID")) or "")
                    out.append(_n("invoice_pending_approval", f"Invoice {did} waits for approval",
                                  "Review the extracted lines and approve or reject the invoice.",
                                  str(r.get(cols.get("lease_id", "Lease_ID")) or "") or None,
                                  str(r.get(cols.get("asset_id", "Asset_ID")) or "") or None, None, did))
    except Exception:
        pass

    report = list(report or [])
    c09 = [i for i in report if i.get("code") == "C09"]
    if not c09 and cashflows is not None:
        try:
            inv = _sheet(workbook, "Invoice_Lines")
            if not inv.empty:
                from fleet_erp.financial.reconcile import reconcile
                c09 = reconcile(inv, cashflows, lease_events=_sheet(workbook, "Lease_Events"),
                                leases=_sheet(workbook, "Leases"))["flags"]
                c09 = [i for i in c09 if i.get("code") == "C09"]
        except Exception:
            c09 = []
    for i in c09:
        lid = str(i.get("key") or "").split("|")[0] or None
        out.append(_n("invoice_difference", f"Invoice differs from calculation ({i.get('key')})",
                      i.get("message") or "", lid, None, None, i.get("key")))

    errs: dict[tuple[str, str], list[dict]] = {}
    for i in report:
        if i.get("severity") == "error":
            errs.setdefault((i.get("code") or "", i.get("sheet") or ""), []).append(i)
    for (code, sheet), items in sorted(errs.items()):
        keys = ", ".join(str(i.get("key")) for i in items[:5]) + ("…" if len(items) > 5 else "")
        out.append(_n("consistency_error", f"{code}: {len(items)} error(s) in {sheet or 'the data'}",
                      f"{items[0].get('message')}" + (f" (+{len(items) - 1} more: {keys})" if len(items) > 1 else ""),
                      None, None, None, f"{code}|{sheet}"))

    order = {"error": 0, "warning": 1, "info": 2}
    out.sort(key=lambda x: (order.get(x["severity"], 3), x["due_date"] or "9999", x["kind"], x["lease_id"] or ""))
    return out


class _Wb:
    """Minimal Dataset-like wrapper around {sheet: DataFrame}."""

    def __init__(self, sheets):
        self.sheets = dict(sheets or {})

    def get(self, name):
        return self.sheets.get(name, pd.DataFrame())


def _sheet(wb, name) -> pd.DataFrame:
    sheets = wb.sheets if hasattr(wb, "sheets") else (wb or {})
    df = sheets.get(name)
    if df is None or not isinstance(df, pd.DataFrame):
        return pd.DataFrame()
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    return df
