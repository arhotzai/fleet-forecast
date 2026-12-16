"""Claim checks for Reserves & claims (QA review F10): the most that can be claimed, which limit
binds, the balance before / after, and warnings. Nothing here changes data."""
from __future__ import annotations

import json

import pandas as pd


def _n(v):
    try:
        f = float(str(v).replace(",", "")) if v not in (None, "") else None
        return None if f is None or pd.isna(f) else f
    except (TypeError, ValueError):
        return None


def _d(v):
    try:
        t = pd.Timestamp(v)
        return None if pd.isna(t) else t.normalize()
    except (TypeError, ValueError):
        return None


def _params(v) -> dict:
    if isinstance(v, dict):
        return v
    try:
        return json.loads(v) if v else {}
    except (TypeError, ValueError):
        return {}


def fmt(x: float) -> str:
    return f"{x:,.2f}".rstrip("0").rstrip(".") if x % 1 else f"{x:,.0f}"


def check_claim(*, lease: dict, rate: dict | None, date, amount, currency=None, invoice=None,
                contribution=None, reference="", balance=None, claims=(), visits=()) -> dict:
    """lease: Leases row. rate: the Lease_Events row (Reimbursable, Reimbursement_Cap, Params).
    balance: the reserve at the claim date (None = unknown). claims: other claims of the same event /
    unit [{date, amount, reference}]. visits: shop visits of the unit / event [{start, back}]."""
    d, amt = _d(date), _n(amount)
    rate = rate or {}
    p = _params(rate.get("Params"))
    ccy = str(lease.get("Currency") or "USD").upper()
    warn: list[dict] = []
    limits: list[tuple[str, float]] = []
    if balance is not None:
        limits.append(("reserve balance", float(balance)))
    cap = _n(rate.get("Reimbursement_Cap"))
    near = [c for c in claims if _d(c.get("date")) is not None and d is not None
            and abs((_d(c["date"]) - d).days) <= 180]
    if cap is not None:
        used = sum(abs(_n(c.get("amount")) or 0) for c in near)
        limits.append(("cap left for this shop visit", max(cap - used, 0.0)))
    inv, lc = _n(invoice), _n(contribution)
    if lc is None:
        lc = _n(p.get("lessor_contribution"))
    if inv is not None:
        limits.append(("invoice less lessor contribution" if lc else "invoice", max(inv - (lc or 0), 0.0)))
    mx = min(limits, key=lambda x: x[1]) if limits else None
    out = {"max_claimable": round(mx[1], 2) if mx else None, "binding": mx[0] if mx else None,
           "limits": [{"name": k, "value": round(v, 2)} for k, v in limits],
           "balance_before": round(balance, 2) if balance is not None else None,
           "balance_after": round(balance - amt, 2) if balance is not None and amt is not None else None,
           "currency": ccy, "warnings": warn, "blocking": False}
    if amt is None or d is None:
        return out
    on = d.strftime("%d %b %Y")
    if balance is not None and amt > balance + 0.005:
        warn.append({"id": "C1", "text": f"Claim {fmt(amt)} is above the reserve {fmt(balance)} on {on}."})
    for k, v in limits:
        if k.startswith("cap") and amt > v + 0.005:
            warn.append({"id": "C2", "text": f"Above the {fmt(cap)} cap for this shop visit ({fmt(v)} left)."})
        if k.startswith("invoice") and amt > v + 0.005:
            warn.append({"id": "C3", "text": f"Above the {k} ({fmt(v)})."})
    r = str(rate.get("Reimbursable") or "").strip().lower()
    if r in ("no", "n", "false", "0"):
        warn.append({"id": "C4", "text": "This reserve is not reimbursable under the lease."})
    vis = [(_d(v.get("start")), _d(v.get("back")) or _d(v.get("start"))) for v in visits]
    vis = [(a, b) for a, b in vis if a is not None]
    match = [(a, b) for a, b in vis if a - pd.Timedelta(days=30) <= d <= b + pd.Timedelta(days=180)]
    if not match:
        warn.append({"id": "C5", "text": "No shop visit of this event near this date."})
    dl, rl = _d(lease.get("Delivery_Date")), _d(lease.get("Redelivery_Date"))
    if match and dl is not None and rl is not None and not any(dl <= a <= rl for a, _b in match):
        warn.append({"id": "C6", "text": "The shop visit started outside the lease."})
    if currency and str(currency).upper() != ccy:
        warn.append({"id": "C7", "text": f"Currency differs from the lease ({ccy})."})
        out["blocking"] = True
    ref = str(reference or "").strip().lower()
    for c in claims:
        cr = str(c.get("reference") or "").strip().lower()
        cd, ca = _d(c.get("date")), _n(c.get("amount"))
        same_amt = ca is not None and abs(abs(ca) - amt) <= 1 and cd is not None and abs((cd - d).days) <= 30
        if (ref and cr == ref) or same_amt:
            warn.append({"id": "C8", "text": f"Looks like a duplicate of {c.get('reference') or 'a claim on ' + str(c.get('date'))}."})
            break
    return out
