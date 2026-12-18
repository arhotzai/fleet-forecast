"""
Invoice workflow helpers (SCHEMA.md §7.1): auto-allocation of extracted lines and the
effects of approving an invoice. Pure functions on a workbook ({sheet: DataFrame}).

* ``allocate(lines, invoice, wb)`` — match lessor + asset (tail / MSN / ESN / APU SN)
  + month to Lease_ID / Unit_ID / Event_ID / Year / Month. Each line gets
  ``Allocation_Confidence`` (0–1) and ``Allocation`` = allocated | unallocated. A line
  below ``CONFIDENCE_MIN`` keeps no Lease_ID/Event_ID (the user picks).
* ``approval_ledger_rows(lines, wb)`` — MR_Ledger Accrual rows an approval posts (track
  A's ``approved_invoice_effects``; utilisation is NEVER changed by an invoice).
* ``balance_changes(rows)`` — MR balance change per component.
"""
from __future__ import annotations

import math
import re

import pandas as pd

CONFIDENCE_MIN = 0.7
_MR_TYPES = {"MR": "MR", "EOL": "EOL"}


def _blank(v) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    return isinstance(v, str) and v.strip() in ("", "nan", "None", "NaT")


def _s(v) -> str:
    if _blank(v):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _norm(v) -> str:
    return re.sub(r"[^A-Z0-9]", "", _s(v).upper())


def _int(v):
    try:
        f = float(v)
        return None if math.isnan(f) else int(f)
    except (TypeError, ValueError):
        return None


def _recs(wb, name) -> list[dict]:
    df = wb.get(name) if wb is not None else None
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return []
    return df.to_dict("records")


def _lessor_match(a: str, b: str) -> bool:
    ta = {t for t in re.findall(r"[a-z0-9]+", a.lower()) if len(t) > 2}
    tb = {t for t in re.findall(r"[a-z0-9]+", b.lower()) if len(t) > 2}
    return bool(ta & tb) or (a.lower() in b.lower()) or (b.lower() in a.lower())


def _assets(wb):
    """ref (normalised) -> set of asset ids it denotes; component -> tail it is on."""
    ref: dict[str, set] = {}
    on_tail: dict[str, str] = {}
    for f in _recs(wb, "Fleet"):
        tail = _s(f.get("Tail"))
        if not tail:
            continue
        for c in ("Tail", "MSN"):
            if _s(f.get(c)):
                ref.setdefault(_norm(f.get(c)), set()).add(tail)
        for c in ("LHENG_ESN", "RHENG_ESN", "APU_SN"):
            u = _s(f.get(c))
            if u:
                ref.setdefault(_norm(u), set()).add(u)
                on_tail.setdefault(u, tail)
    for c in _recs(wb, "Components"):
        cid = _s(c.get("Component_ID") or c.get("Unit_ID"))
        if cid:
            ref.setdefault(_norm(cid), set()).add(cid)
            if _s(c.get("Installed_On_Tail")):
                on_tail.setdefault(cid, _s(c.get("Installed_On_Tail")))
    for le in _recs(wb, "Leases"):
        a = _s(le.get("Asset_ID"))
        if a:
            ref.setdefault(_norm(a), set()).add(a)
    return ref, on_tail


def _in_period(lease: dict, y, m) -> bool:
    if y is None or m is None:
        return True
    start = pd.to_datetime(lease.get("Delivery_Date"), errors="coerce")
    end = pd.to_datetime(lease.get("Redelivery_Date"), errors="coerce")
    first = pd.Timestamp(year=y, month=m, day=1)
    last = first + pd.offsets.MonthEnd(0)
    return (pd.isna(start) or start <= last) and (pd.isna(end) or end >= first)


def allocate(lines: list[dict], invoice: dict, wb: dict) -> list[dict]:
    leases = {_s(le.get("Lease_ID")): le for le in _recs(wb, "Leases") if _s(le.get("Lease_ID"))}
    events = _recs(wb, "Lease_Events")
    ref_index, on_tail = _assets(wb)
    lessor = _s(invoice.get("lessor"))
    inv_date = pd.to_datetime(invoice.get("invoice_date"), errors="coerce")
    out = []
    for ln in lines:
        ln = dict(ln)
        why = []
        y, m = _int(ln.get("Year")), _int(ln.get("Month"))
        if (y is None or m is None) and invoice.get("year") and invoice.get("month"):
            y, m = _int(invoice["year"]), _int(invoice["month"])
            why.append("month from the document")
        if (y is None or m is None) and not pd.isna(inv_date):
            y, m = inv_date.year, inv_date.month
            why.append("month from the invoice date")
        ln["Year"], ln["Month"] = y, m
        lt = _s(ln.get("Line_Type")) or "Other"
        ref = _s(ln.get("Asset_Ref")) or _s(ln.get("Unit_ID")) or _s(invoice.get("asset_id"))
        assets = set(ref_index.get(_norm(ref), set())) if ref else set()
        tails = {on_tail.get(a, a) for a in assets}
        conf = 0.0
        given = _s(ln.get("Lease_ID")) or _s(invoice.get("lease_id"))
        if given in leases:
            cands, conf = [given], 1.0
            why.append("lease given")
        else:
            cands = [lid for lid, le in leases.items()
                     if _s(le.get("Asset_ID")) in (assets | tails)]
            if lessor:
                by_lessor = [lid for lid in cands if not _s(leases[lid].get("Lessor"))
                             or _lessor_match(lessor, _s(leases[lid].get("Lessor")))]
                cands = by_lessor
            cands = [lid for lid in cands if _in_period(leases[lid], y, m)]
            if len(cands) == 1:
                conf = 0.9
                why.append(f"asset {ref} → lease {cands[0]}")
            elif not cands and not assets and lessor:
                only = [lid for lid, le in leases.items()
                        if _lessor_match(lessor, _s(le.get("Lessor"))) and _in_period(le, y, m)]
                if len(only) == 1:
                    cands, conf = only, 0.6
                    why.append("lease from lessor only")
        lease_id = cands[0] if len(cands) == 1 else None
        if lease_id is None:
            why.append("no single matching lease" if cands or assets else f"asset '{ref}' not found")
        event_id, unit_id = _s(ln.get("Event_ID")) or None, _s(ln.get("Unit_ID")) or None
        if lease_id and lt in _MR_TYPES:
            evs = [e for e in events if _s(e.get("Lease_ID")) == lease_id
                   and _s(e.get("Payment_Type")).upper() in ("", _MR_TYPES[lt])]
            comps = {a for a in assets if a not in leases.get(lease_id, {}).get("Asset_ID", "")}
            if comps:
                evs = [e for e in evs if _s(e.get("Unit_ID")) in comps] or evs
            if event_id:
                hit = [e for e in evs if _norm(e.get("Event_ID")) == _norm(event_id)]
                evs = hit or [e for e in evs if _norm(e.get("Event_ID")) and
                              _norm(e.get("Event_ID")) in _norm(event_id + " " + _s(ln.get("Notes")))]
            if len({(_s(e.get("Event_ID")), _s(e.get("Unit_ID"))) for e in evs}) == 1:
                e = evs[0]
                event_id = _s(e.get("Event_ID"))
                unit_id = _s(e.get("Unit_ID")) or (sorted(comps)[0] if len(comps) == 1 else None)
                why.append(f"event {event_id}")
            else:
                conf = min(conf, 0.5)
                event_id = None
                why.append("event not identified" if not evs else "several possible events")
        elif lease_id and not unit_id and len(assets) == 1:
            unit_id = next(iter(assets))
        if y is None or m is None:
            conf = min(conf, 0.5)
            why.append("no month")
        ok = conf >= CONFIDENCE_MIN
        ln.update({"Lease_ID": lease_id if ok else None, "Event_ID": event_id if ok else None,
                   "Unit_ID": unit_id if ok else (_s(ln.get("Unit_ID")) or None),
                   "Asset_Ref": ref or None, "Allocation_Confidence": round(conf, 2),
                   "Allocation": "allocated" if ok else "unallocated",
                   "Allocation_Note": "; ".join(why)})
        out.append(ln)
    return out


def _local_ledger(lines: list[dict]) -> list[dict]:
    out = []
    for ln in lines:
        y, m, amt = _int(ln.get("Year")), _int(ln.get("Month")), ln.get("Amount")
        if (y is None or m is None or _s(ln.get("Line_Type")).upper() != "MR" or _blank(amt)
                or float(amt) < 0 or not _s(ln.get("Lease_ID")) or not _s(ln.get("Event_ID"))):
            continue
        out.append({"Lease_ID": _s(ln.get("Lease_ID")), "Event_ID": _s(ln.get("Event_ID")),
                    "Unit_ID": _s(ln.get("Unit_ID")), "Date": f"{y:04d}-{m:02d}-01",
                    "Type": "Accrual",
                    "Reference": f"{_s(ln.get('Invoice_No')) or _s(ln.get('Doc_ID'))}/{_s(ln.get('Line_No'))}",
                    "Amount": float(amt), "Currency": _s(ln.get("Currency")),
                    "Notes": "from approved invoice"})
    return out


def approval_ledger_rows(lines: list[dict], wb: dict, cashflows=None) -> list[dict]:
    """MR_Ledger rows an approval posts: ONLY the invoiced MR amounts (SCHEMA §7.1 step 6;
    utilisation is never changed). Uses track A's ``approved_invoice_effects`` and keeps
    the rows that come from MR lines (Accrual, and Claim for a negative MR line)."""
    # a credit note against a maintenance claim (Category claims, MR > 0) gives money back to the
    # reserve: posted as an Adjustment (a Claim row is always a reduction), never as an Accrual
    lines = [dict(ln, Approved=True) for ln in lines if _s(ln.get("Category")).lower() != "other"]
    adj = {_ref(ln) for ln in lines if _claim_credit(ln)}
    lines = [dict(ln, Line_Type="Adjustment") if _claim_credit(ln) else ln for ln in lines]
    try:
        from fleet_erp.financial.reconcile import approved_invoice_effects
        res = approved_invoice_effects(pd.DataFrame(lines), cashflows)
        parts = list(res) if isinstance(res, tuple) else [res]
        # the element whose rows look like MR_Ledger rows (order-independent)
        ledger = next((p for p in parts if isinstance(p, list) and p and "Type" in p[0]), [])
    except ImportError:
        ledger = _local_ledger(lines)
    # a credit note against maintenance reserves (MR < 0, not a claim) lowers the invoiced reserve of
    # its month: a negative Accrual (netted with the invoice), not a Claim
    neg = {_ref(ln) for ln in lines if _mr_credit(ln)}
    out = []
    for r in ledger:
        t = _s(r.get("Type"))
        if t == "Claim" and _s(r.get("Reference")) in neg:
            out.append({**r, "Type": "Accrual", "Amount": -abs(float(r.get("Amount") or 0.0))})
        elif t in ("Accrual", "Claim") or (t == "Adjustment" and _s(r.get("Reference")) in adj):
            out.append(dict(r))
    return out


def _mr_credit(ln: dict) -> bool:
    try:
        amt = float(ln.get("Amount"))
    except (TypeError, ValueError):
        return False
    return (_s(ln.get("Line_Type")) == "MR" and amt < 0 and _s(ln.get("Category")).lower() != "claims"
            and (_s(ln.get("Doc_Type")).lower() == "credit_note" or _s(ln.get("Category")).lower() == "maintenance"))


def _ref(ln: dict) -> str:
    return f"{_s(ln.get('Invoice_No')) or _s(ln.get('Doc_ID'))}/{line_no(ln)}"


def _claim_credit(ln: dict) -> bool:
    try:
        amt = float(ln.get("Amount"))
    except (TypeError, ValueError):
        return False
    return (_s(ln.get("Line_Type")) == "MR" and _s(ln.get("Category")).lower() == "claims" and amt > 0)


def reversal_rows(rows: list[dict], by: str, what: str = "replaced") -> list[dict]:
    """MR_Ledger rows that take back ``rows`` (posted for an invoice that a later one replaces, or for a
    line that is reopened): Accrual / Adjustment → the same type with the opposite amount; Claim → an
    Adjustment giving the amount back. Reference "<ref> replaced" / "<ref> reopened"."""
    out = []
    for r in rows:
        t, amt = _s(r.get("Type")), float(r.get("Amount") or 0.0)
        note = f"replaced by {by}" if what == "replaced" else f"reopened: {by}"
        out.append({**r, "Type": "Adjustment" if t == "Claim" else t, "Amount": abs(amt) if t == "Claim" else -amt,
                    "Reference": f"{_s(r.get('Reference'))} {what}", "Notes": note})
    return out


def posted_rows(line: dict, ledger: list[dict]) -> list[dict]:
    """The MR_Ledger rows an approved line posted that are still in force: Reference "<ref>" or
    "<ref> (n)" (a later approval after a reopen), not yet taken back by a "<ref…> reopened" row."""
    base = _ref(line)
    lid, eid = _s(line.get("Lease_ID")), _s(line.get("Event_ID"))
    mine = [r for r in ledger if _s(r.get("Lease_ID")) == lid and _s(r.get("Event_ID")) == eid
            and re.fullmatch(re.escape(base) + r"(?: \(\d+\))?(?: reopened)?", _s(r.get("Reference")))]
    undone = {_s(r.get("Reference"))[:-len(" reopened")] for r in mine if _s(r.get("Reference")).endswith(" reopened")}
    return [r for r in mine if not _s(r.get("Reference")).endswith(" reopened") and _s(r.get("Reference")) not in undone]


def unique_refs(rows: list[dict], ledger: list[dict]) -> list[dict]:
    """Give a new posting a Reference not used yet for the same reserve, date and type ("<ref> (2)" …): a
    line approved again after a reopen never overwrites the row its reopen took back."""
    def key(r, ref):
        return (_s(r.get("Lease_ID")), _s(r.get("Event_ID")), _s(r.get("Unit_ID")), _s(r.get("Date"))[:10],
                _s(r.get("Type")), ref)
    used = {key(r, _s(r.get("Reference"))) for r in ledger}
    out = []
    for r in rows:
        ref, n = _s(r.get("Reference")), 1
        new = ref
        while key(r, new) in used:
            n += 1
            new = f"{ref} ({n})"
        used.add(key(r, new))
        out.append({**r, "Reference": new} if new != ref else r)
    return out


_SIGN = {"accrual": 1, "adjustment": 1, "claim": -1, "reimbursement": -1, "payment": 0, "transfer": 1,
         "close_paid": -1, "close_kept": -1}


def balances(ledger_rows: list[dict], wb: dict) -> list[dict]:
    """MR balance per component before / after posting ``ledger_rows``:
    before = latest MR_Opening_Balances + Σ existing MR_Ledger (Accrual/Adjustment +,
    Claim/Reimbursement −, Payment 0); after = before + the new rows."""
    def k(r):
        return (_s(r.get("Lease_ID")), _s(r.get("Event_ID")), _s(r.get("Unit_ID")))
    keys = list(dict.fromkeys(k(r) for r in ledger_rows))
    opening: dict[tuple, tuple] = {}
    for r in _recs(wb, "MR_Opening_Balances"):
        d = pd.to_datetime(r.get("As_Of_Date"), errors="coerce")
        cur = opening.get(k(r))
        if cur is None or (not pd.isna(d) and (pd.isna(cur[0]) or d > cur[0])):
            opening[k(r)] = (d, float(r.get("Balance") or 0), _s(r.get("Currency")))
    def total(rows):
        acc: dict[tuple, float] = {}
        for r in rows:
            amt = r.get("Amount")
            if _blank(amt):
                continue
            from fleet_erp.financial.loader import ledger_type
            t = ledger_type(r.get("Type")).lower()
            # Accrual / Adjustment / Transfer keep their sign (a credit note is a negative Accrual); Claim,
            # Reimbursement and a closed balance always lower the reserve
            v = float(amt) if t in ("accrual", "adjustment", "transfer") else _SIGN.get(t, 0) * abs(float(amt))
            acc[k(r)] = acc.get(k(r), 0.0) + v
        return acc
    existing, new = total(_recs(wb, "MR_Ledger")), total(ledger_rows)
    out = []
    for key in keys:
        o = opening.get(key)
        before = round((o[1] if o else 0.0) + existing.get(key, 0.0), 2)
        cur = next((_s(r.get("Currency")) for r in ledger_rows if k(r) == key and _s(r.get("Currency"))),
                   o[2] if o else "")
        out.append({"lease_id": key[0], "event_id": key[1], "unit_id": key[2] or None,
                    "before": before, "after": round(before + new.get(key, 0.0), 2),
                    "change": round(new.get(key, 0.0), 2), "currency": cur or None})
    return out


def ledger_view(rows: list[dict]) -> list[dict]:
    return [{"lease_id": r.get("Lease_ID"), "event_id": r.get("Event_ID"), "unit_id": r.get("Unit_ID") or None,
             "date": r.get("Date"), "type": r.get("Type"), "amount": r.get("Amount"),
             "currency": r.get("Currency") or None, "reference": r.get("Reference")} for r in rows]


def enrich(lines: list[dict], recon_rows: list[dict], wb: dict) -> list[dict]:
    """Add the comparison fields the UI shows next to each line: Calculated_Amount /
    _Rate / _Quantity (from the reconciliation), Our_FH / Our_FC (Historic_Utilization
    of the unit's aircraft that month), allocation_confidence + unallocated."""
    _, on_tail = _assets(wb)
    tails = {_s(f.get("Tail")) for f in _recs(wb, "Fleet")}
    lease_asset = {_s(le.get("Lease_ID")): _s(le.get("Asset_ID")) for le in _recs(wb, "Leases")}
    hist = {}
    for h in _recs(wb, "Historic_Utilization"):
        y, m = _int(h.get("Year")), _int(h.get("Month"))
        if y is not None and m is not None:
            hist[(_s(h.get("Tail")), y, m)] = (h.get("FHs"), h.get("FCs"))
    by_key = {}
    for r in recon_rows or []:
        kk = tuple(_s(r.get(c)) for c in ("lease_id", "event_id", "unit_id")) + (
            _int(r.get("year")), _int(r.get("month")), _s(r.get("line_type")).upper())
        by_key.setdefault(kk, r)
    out = []
    for ln in lines:
        ln = dict(ln)
        y, m = _int(ln.get("Year")), _int(ln.get("Month"))
        lt = _s(ln.get("Line_Type")).upper()
        kk = (_s(ln.get("Lease_ID")), _s(ln.get("Event_ID")), _s(ln.get("Unit_ID")), y, m, lt)
        r = by_key.get(kk) or next((v for key, v in by_key.items()
                                     if key[0] == kk[0] and key[1] == kk[1] and key[3:] == kk[3:]), None)
        ln["Calculated_Amount"] = r.get("calculated_amount") if r else None
        ln["Calculated_Rate"] = r.get("calculated_rate") if r else None
        ln["Calculated_Quantity"] = r.get("calculated_quantity") if r else None
        ln["Difference"] = r.get("difference") if r else None
        ln["Flagged"] = bool(r.get("flagged")) if r else False
        unit = _s(ln.get("Unit_ID")) or lease_asset.get(_s(ln.get("Lease_ID")), "")
        tail = unit if unit in tails else on_tail.get(unit, unit)
        fh_fc = hist.get((tail, y, m)) if y is not None and m is not None else None
        ln["Our_FH"] = None if not fh_fc or _blank(fh_fc[0]) else fh_fc[0]
        ln["Our_FC"] = None if not fh_fc or _blank(fh_fc[1]) else fh_fc[1]
        conf = ln.get("Allocation_Confidence", ln.get("allocation_confidence"))
        ln["allocation_confidence"] = conf
        ln["unallocated"] = (_s(ln.get("Allocation")) == "unallocated"
                             or (lt not in ("", "OTHER") and not _s(ln.get("Lease_ID"))))
        out.append(ln)
    return out


def balance_changes(ledger_rows: list[dict]) -> list[dict]:
    """MR balance change per component (Lease, Event, Unit) from the ledger rows."""
    acc: dict[tuple, dict] = {}
    for r in ledger_rows:
        k = (_s(r.get("Lease_ID")), _s(r.get("Event_ID")), _s(r.get("Unit_ID")))
        a = acc.setdefault(k, {"lease_id": k[0], "event_id": k[1], "unit_id": k[2] or None,
                               "currency": _s(r.get("Currency")) or None, "change": 0.0, "rows": 0})
        a["change"] = round(a["change"] + float(r.get("Amount") or 0), 2)
        a["rows"] += 1
    return list(acc.values())


# ───────────── Invoice Controlling: per-line decisions (cashflow_by_asset.md §9.5) ─────────────
REJECTED_PREFIX = "Rejected:"


def _yes(v) -> bool:
    return v is True or _s(v).lower() in ("true", "yes", "y", "1", "1.0")


def line_no(ln: dict) -> str:
    return _s(ln.get("Line_No"))


def line_state(ln: dict) -> str:
    """pending | approved | rejected (Approved = Yes; Notes "Rejected: <reason>"; else pending)."""
    if _yes(ln.get("Approved")):
        return "approved"
    if _s(ln.get("Notes")).lower().startswith(REJECTED_PREFIX.lower()):
        return "rejected"
    return "pending"


def needs_decision(ln: dict) -> bool:
    """Every line except type Other (interest, fees …) is approved or rejected."""
    return (_s(ln.get("Line_Type")) or "Other") != "Other"


def is_assigned(ln: dict) -> bool:
    """Assigned to a lease (and, for MR, to one rate): may be approved."""
    if not needs_decision(ln) or not _s(ln.get("Lease_ID")) or _s(ln.get("Allocation")) == "unallocated":
        return False
    return _s(ln.get("Line_Type")) == "Rent" or bool(_s(ln.get("Event_ID")))


def doc_status(lines: list[dict], flagged: set | None = None) -> str:
    """Invoice status from its line decisions (§9.5): pending_approval while any assigned line is
    pending; rejected when every decided line is rejected; approved_with_difference when an
    approved line is flagged (``flagged`` = its Line_No values) or any line is rejected; else
    approved."""
    flagged = {str(x) for x in (flagged or ())}
    dec = [ln for ln in lines if needs_decision(ln)]
    if any(line_state(ln) == "pending" for ln in dec if is_assigned(ln)):
        return "pending_approval"
    decided = [ln for ln in dec if line_state(ln) != "pending"]
    if not decided:
        return "pending_approval"
    states = [line_state(ln) for ln in decided]
    if all(s == "rejected" for s in states):
        return "rejected"
    if "rejected" in states or any(line_state(ln) == "approved" and line_no(ln) in flagged for ln in decided):
        return "approved_with_difference"
    return "approved"
