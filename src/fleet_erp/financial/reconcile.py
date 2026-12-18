"""
Invoice reconciliation — docs/finance/invoice_reconciliation.md (SCHEMA §7, check C09).

``reconcile(invoice_lines_df, cashflows_df, lease_events=None, leases=None)`` — pure, never
raises on empty input.

* Invoice lines: the ``Invoice_Lines`` sheet layout (Doc_ID, Invoice_No, Line_No, Lease_ID,
  Event_ID, Unit_ID, Year, Month, Line_Type, Quantity, Quantity_Unit, Rate, Amount, Currency,
  Notes); lower-case column names are accepted too.
* Cash flows: the financial engine's lines (``engine.LINE_COLUMNS``) or the SCHEMA §6 layout.
  Pass COMPUTED values (``engine.run_full(..., use_ledger=False)``), never the ledger override.
* ``lease_events`` (optional, the Lease_Events sheet) resolves a blank invoice Unit_ID: the
  Unit_ID of the single Lease_Events row for (Lease_ID, Event_ID) — blank there means "every
  unit that row covers"; 0 rows → "event not in Lease_Events", > 1 distinct units → "ambiguous
  unit". ``leases`` (optional) gives each lease's currency.

Type mapping: Rent → RENT; MR with Amount ≥ 0 → MR_ACCRUAL, < 0 → MR_CLAIM; EOL → EOL_COMP;
Adjustment → ADJ_DEBIT + ADJ_CREDIT; Other → never matched. Both sides are aggregated per key
(Lease_ID, Event_ID, Unit_ID, Year, Month, type): Q = Σ quantity, A = Σ amount.

Per key: ΔA = A_i − A_c (2 dp), ΔA% = ΔA / |A_c| × 100 (blank if A_c = 0). User decision
(SCHEMA §0.1): C09 (``flagged``) on EVERY difference |Δ| ≥ 0.01 in amount, quantity or rate
(``FLAG_MIN_DIFF``; the spec's tolerance band is kept behind ``FLAG_MIN_DIFF = None``). Rate
compared only when both sides have exactly one line and the invoice gives a Rate. Explanation: utilisation part (Q_i − Q_c)·R_c, rate part
(R_i − R_c)·Q_i, residual = ΔA − both.

Each row carries ``status`` (matched / invoice_only / calculated_only — the app's vocabulary)
and ``result`` (OK / C09 / UNMATCHED_INVOICE / NOT_INVOICED — the spec's). Calculated lines
with no invoice are listed only for (lease, year, month) that have at least one invoice line.
"""

from __future__ import annotations

import math

import pandas as pd

# User decision 2026-12-07 (SCHEMA §0.1): flag EVERY difference |Δ| ≥ 0.01 in amount, quantity
# or rate — no tolerance band for now. One setting; set FLAG_MIN_DIFF = None to go back to the
# spec's band (amount max(1, 0.5 % of calculated), rate 0.005, quantity max(1, 0.5 %)).
FLAG_MIN_DIFF: float | None = 0.01
BAND = {"amount_abs": 1.0, "amount_pct": 0.5, "rate": 0.005, "qty_abs": 1.0, "qty_pct": 0.5}


def _tol(kind: str, calc_value: float | None) -> float:
    if FLAG_MIN_DIFF is not None:
        return FLAG_MIN_DIFF - 1e-9          # |Δ| ≥ 0.01 → flagged
    c = abs(calc_value or 0.0)
    if kind == "amount":
        return max(BAND["amount_abs"], c * BAND["amount_pct"] / 100.0) + 1e-9
    if kind == "rate":
        return BAND["rate"] + 1e-9
    return max(BAND["qty_abs"], c * BAND["qty_pct"] / 100.0) + 1e-9

_ENGINE_TYPE = {"RENT": "Rent", "RENT_REDUCTION": "Rent", "MR_ACCRUAL": "MR", "MR_CLAIM": "Claim", "EOL_COMP": "EOL",
                "ADJ_DEBIT": "Adjustment", "ADJ_CREDIT": "Adjustment",
                "ANNUAL_ADJUSTMENT": "Adjustment"}
_MATCHABLE = {"Rent", "MR", "Claim", "EOL", "Adjustment"}


def _blank(v) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    if isinstance(v, str) and v.strip() in ("", "nan", "None", "NaT"):
        return True
    try:
        return bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


def _s(v) -> str:
    if _blank(v):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _n(v):
    if _blank(v):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def _r2(x):
    return None if x is None else round(float(x) + 0.0, 2)


def _lower(df) -> list[dict]:
    if df is None:
        return []
    if isinstance(df, list):
        recs = df
    elif isinstance(df, pd.DataFrame):
        if df.empty:
            return []
        recs = df.to_dict("records")
    else:
        return []
    return [{str(k).strip().lower(): v for k, v in r.items()} for r in recs]


def _calc_rows(cashflows_df) -> list[dict]:
    out = []
    for r in _lower(cashflows_df):
        typ = _s(r.get("type")).upper()
        if typ:
            lt = _ENGINE_TYPE.get(typ)
        else:
            lt = _s(r.get("line_type")).capitalize()
            lt = {"Mr": "MR", "Eol": "EOL"}.get(lt, lt)
        if lt not in _MATCHABLE:
            continue
        m = r.get("month")
        if isinstance(m, pd.Timestamp) or (isinstance(m, str) and "-" in m):
            t = pd.Timestamp(m)
            y, mo = t.year, t.month
        else:
            y, mo = _n(r.get("year")), _n(m)
        if y is None or mo is None:
            continue
        out.append({"lease_id": _s(r.get("lease_id")), "event_id": _s(r.get("event_id")),
                    "unit_id": _s(r.get("unit_id")), "year": int(y), "month": int(mo), "line_type": lt,
                    # a rent reduction nets the month's rent; its days are not extra rent quantity
                    "quantity": None if typ == "RENT_REDUCTION" else _n(r.get("units", r.get("quantity"))),
                    "rate": _n(r.get("rate")),
                    "amount": _n(r.get("amount")) or 0.0, "currency": _s(r.get("currency")),
                    "tag": _s(r.get("tag")), "used": False})
    return out


def _agg(lines: list[dict]) -> dict:
    amt = sum(x["amount"] or 0.0 for x in lines)
    qtys = [x["quantity"] for x in lines if x["quantity"] is not None]
    qty = sum(qtys) if qtys else None
    if len(lines) == 1 and lines[0]["rate"] is not None:
        rate = lines[0]["rate"]
    elif qty:
        rate = amt / qty
    else:
        rate = None
    return {"quantity": qty, "rate": rate, "amount": amt, "n": len(lines),
            "currency": "/".join(sorted({x["currency"] for x in lines if x["currency"]})),
            "tags": sorted({x["tag"] for x in lines if x.get("tag")})}


def _lease_event_units(lease_events) -> dict[tuple[str, str], set]:
    out: dict[tuple[str, str], set] = {}
    for r in _lower(lease_events):
        lid, eid = _s(r.get("lease_id")), _s(r.get("event_id"))
        if lid and eid:
            out.setdefault((lid, eid), set()).add(_s(r.get("unit_id")))
    return out


def reconcile(invoice_lines_df, cashflows_df, lease_events=None, leases=None) -> dict:
    """{rows, not_invoiced, flags, summary} — see module docstring."""
    calc = _calc_rows(cashflows_df)
    lev_units = _lease_event_units(lease_events) if lease_events is not None else None
    lease_cur = {_s(r.get("lease_id")): _s(r.get("currency")) or "USD" for r in _lower(leases)}
    for c in calc:
        lease_cur.setdefault(c["lease_id"], c["currency"])
    calc_events = {(c["lease_id"], c["event_id"]) for c in calc}

    flags: list[dict] = []
    groups: dict[tuple, dict] = {}
    unmatched: list[dict] = []
    seen_lines: set = set()
    months_seen: set[tuple[str, int, int]] = set()

    for r in _lower(invoice_lines_df):
        y, m = _n(r.get("year")), _n(r.get("month"))
        if y is None or m is None:
            continue
        y, m = int(y), int(m)
        lid, eid, uid = _s(r.get("lease_id")), _s(r.get("event_id")), _s(r.get("unit_id"))
        doc = _s(r.get("doc_id")) or _s(r.get("invoice_no"))
        ln = _s(r.get("line_no"))
        amt = _n(r.get("amount"))
        raw_t = _s(r.get("line_type")).upper()
        lt = {"RENT": "Rent", "EOL": "EOL", "ADJUSTMENT": "Adjustment"}.get(raw_t)
        if raw_t == "MR":
            lt = "Claim" if (amt or 0.0) < 0 else "MR"
        line = {"doc_id": _s(r.get("doc_id")), "invoice_no": _s(r.get("invoice_no")), "line_no": ln,
                "quantity": _n(r.get("quantity")), "rate": _n(r.get("rate")), "amount": amt,
                "quantity_unit": _s(r.get("quantity_unit")), "currency": _s(r.get("currency")),
                "approved": _s(r.get("approved")).lower() in ("yes", "y", "true", "1"),
                "reported_fh": _n(r.get("reported_fh")), "reported_fc": _n(r.get("reported_fc"))}
        base = {"lease_id": lid, "event_id": eid, "unit_id": uid, "year": y, "month": m,
                "line_type": lt or (raw_t.capitalize() or "Other")}
        months_seen.add((lid, y, m))
        if (doc, ln) in seen_lines:
            flags.append({"code": "DUP", "severity": "error", "sheet": "Invoice_Lines", "key": f"{doc}|{ln}",
                          "field": "Line_No", "file_value": ln, "derived_value": None, "db_value": None,
                          "message": f"Invoice line {doc}|{ln} appears twice — second copy ignored."})
            continue
        seen_lines.add((doc, ln))

        reason = None
        if lt is None:
            reason = "not modelled (Line_Type Other)"
        elif line["currency"] and lease_cur.get(lid) and line["currency"] != lease_cur[lid]:
            reason = f"currency {line['currency']} ≠ lease currency {lease_cur[lid]}"
        elif lt != "Rent":
            if lev_units is not None:
                units = lev_units.get((lid, eid))
                if not units:
                    reason = "event not in Lease_Events"
                elif not uid:
                    if len(units) > 1:
                        reason = "ambiguous unit"
                    else:
                        uid = next(iter(units))   # may be '' = every unit of that row
            elif (lid, eid) not in calc_events:
                reason = "event not in Lease_Events"
        if reason:
            unmatched.append({**base, **line, "reason": reason})
            continue
        k = (lid, eid if lt != "Rent" else "", uid if lt != "Rent" else "", y, m, lt)
        g = groups.setdefault(k, {"lines": [], "docs": set()})
        g["lines"].append(line)
        g["docs"].add(doc)

    rows: list[dict] = []

    def _row(base, inv, cal, status, result, flagged, message, **extra):
        return {**base, "invoiced_quantity": inv.get("quantity"), "invoiced_rate": inv.get("rate"),
                "invoiced_amount": _r2(inv.get("amount")), "calculated_quantity": cal.get("quantity"),
                "calculated_rate": cal.get("rate"), "calculated_amount": _r2(cal.get("amount")),
                "difference": extra.pop("difference", None), "difference_pct": extra.pop("difference_pct", None),
                "currency": extra.pop("currency", ""), "status": status, "result": result, "flagged": flagged,
                "message": message, **extra}

    for (lid, eid, uid, y, m, lt), g in groups.items():
        sel = [c for c in calc if c["lease_id"] == lid and c["year"] == y and c["month"] == m
               and c["line_type"] == lt and (lt == "Rent" or c["event_id"] == eid)
               and (not uid or c["unit_id"] == uid)]
        inv = _agg([{**x, "tag": ""} for x in g["lines"]])
        if inv["n"] == 1 and g["lines"][0]["rate"] is not None:
            inv["rate"] = g["lines"][0]["rate"]
        base = {"lease_id": lid, "event_id": eid, "unit_id": uid, "year": y, "month": m, "line_type": lt,
                "documents": sorted(g["docs"]), "approved": all(x["approved"] for x in g["lines"]),
                "lines": [f"{x['doc_id'] or x['invoice_no']}|{x['line_no']}" for x in g["lines"]]}
        key = f"{lid}|{eid or '-'}|{uid or '-'}|{y}-{m:02d}|{lt}"
        if len(g["docs"]) > 1:
            flags.append({"code": "C09", "severity": "warning", "sheet": "Invoice_Lines", "key": key,
                          "field": "Doc_ID", "file_value": sorted(g["docs"]), "derived_value": None,
                          "db_value": None, "message": f"{key}: invoiced on {len(g['docs'])} documents."})
        if not sel:
            rows.append(_row(base, inv, {}, "invoice_only", "UNMATCHED_INVOICE", True,
                             "no calculated line (month outside the lease/periods?)",
                             currency=inv["currency"]))
            continue
        for c in sel:
            c["used"] = True
        cal = _agg(sel)
        A_i, A_c = round(inv["amount"], 2), round(cal["amount"], 2)
        dA = round(A_i - A_c, 2)
        tol = _tol("amount", A_c)
        pct = round(dA / abs(A_c) * 100.0, 4) if A_c else None
        reasons, info = [], []
        if abs(dA) > tol:
            reasons.append(f"amount differs by {dA:,.2f}")
        rate_diff = (inv["n"] == 1 and cal["n"] == 1 and inv["rate"] is not None and cal["rate"] is not None
                     and abs(inv["rate"] - cal["rate"]) > _tol("rate", cal["rate"]))
        if rate_diff:
            reasons.append(f"rate {inv['rate']:,.4f} vs calculated {cal['rate']:,.4f} "
                           f"(Δ {inv['rate'] - cal['rate']:,.4f})")
        Qi, Qc = inv["quantity"], cal["quantity"]
        if Qi is not None and Qc is not None and abs(round(Qi - Qc, 6)) > _tol("quantity", Qc):
            (reasons if (reasons or FLAG_MIN_DIFF is not None) else info).append(
                f"lessor utilisation ≠ ours ({Qi:,.2f} vs {Qc:,.2f})")
        util_part = rate_part = resid = None
        if Qi is not None and Qc is not None and cal["rate"] is not None:
            Ri = inv["rate"] if inv["rate"] is not None else (inv["amount"] / Qi if Qi else None)
            if Ri is not None:
                util_part = round((Qi - Qc) * cal["rate"], 4)
                rate_part = round((Ri - cal["rate"]) * Qi, 4)
                resid = round(dA - util_part - rate_part, 4)
        flagged = bool(reasons)
        rows.append(_row(base, inv, cal, "matched", "C09" if flagged else "OK", flagged,
                         "; ".join(reasons + info), difference=dA, difference_pct=pct,
                         currency=inv["currency"] or cal["currency"], tolerance=round(max(tol, 0.0), 2),
                         utilisation_part=util_part, rate_part=rate_part, rounding_residual=resid,
                         calculated_tags=cal["tags"]))
        if flagged:
            flags.append({"code": "C09", "severity": "warning", "sheet": "Invoice_Lines", "key": key,
                          "field": "Amount", "file_value": A_i, "derived_value": A_c, "db_value": None,
                          "message": f"{key}: " + "; ".join(reasons) + "."
                                     + (" Invoice approved — the difference stays flagged." if base["approved"] else "")})

    for u in unmatched:
        base = {k: u[k] for k in ("lease_id", "event_id", "unit_id", "year", "month", "line_type")}
        base["documents"] = [u["doc_id"] or u["invoice_no"]]
        base["lines"] = [f"{u['doc_id'] or u['invoice_no']}|{u['line_no']}"]
        base["approved"] = u["approved"]
        rows.append(_row(base, u, {}, "invoice_only", "UNMATCHED_INVOICE", True, u["reason"],
                         currency=u["currency"]))

    cgroups: dict[tuple, list[dict]] = {}
    for c in calc:
        if c["used"] or (c["lease_id"], c["year"], c["month"]) not in months_seen:
            continue
        cgroups.setdefault((c["lease_id"], c["event_id"], c["unit_id"], c["year"], c["month"],
                            c["line_type"]), []).append(c)
    not_inv = []
    for (lid, eid, uid, y, m, lt), lines in sorted(cgroups.items()):
        cal = _agg(lines)
        not_inv.append(_row({"lease_id": lid, "event_id": eid, "unit_id": uid, "year": y, "month": m,
                             "line_type": lt, "documents": [], "lines": [], "approved": False}, {}, cal,
                            "calculated_only", "NOT_INVOICED", False, "calculated, not on any invoice",
                            currency=cal["currency"], calculated_tags=cal["tags"]))

    rows += not_inv
    summ = {"keys": len(rows),
            "ok": sum(1 for r in rows if r["result"] == "OK"),
            "c09": sum(1 for r in rows if r["result"] == "C09"),
            "unmatched_invoice": sum(1 for r in rows if r["result"] == "UNMATCHED_INVOICE"),
            "not_invoiced": len(not_inv)}
    return {"rows": rows, "not_invoiced": not_inv, "flags": flags, "summary": summ}


# ─────────────────────────── approval effects (SCHEMA §7.1 step 6) ───────────────────────────

def _yes(v) -> bool:
    return _s(v).lower() in ("yes", "y", "true", "1")


def approved_invoice_effects(invoice_lines, cashflows=None, leases=None):
    """What approving an invoice changes — pure, nothing is applied here (track B posts it on
    approval). User rule (SCHEMA §0.1 / §7.1, corrected 2026-12-07): approval affects ONLY the MR
    reserve balance per component. It NEVER changes utilisation; lessor-reported FH/FC
    (Reported_FH / Reported_FC / Quantity) stay on the lines for comparison only.

    Returns ``(balance_changes, ledger_rows)`` (this order keeps track B's
    ``_, ledger = approved_invoice_effects(lines, None, leases)`` call working; ``leases`` is
    accepted for that call and not needed):

    * ``ledger_rows``: MR_Ledger rows (sheet layout) — MR lines with Amount ≥ 0 → Accrual,
      MR lines < 0 → Claim, Adjustment lines with an Event_ID → Adjustment. Date = first day of
      the month the line covers; Reference = Invoice_No (or Doc_ID) / Line_No.
    * ``balance_changes``: per (Lease_ID, Event_ID, Unit_ID): {posted, computed, delta, months}
      — ``posted`` = Σ ledger amounts (claims negative); with ``cashflows`` (COMPUTED lines,
      ``engine.run_full(..., use_ledger=False)``) ``computed`` = Σ computed MR_ACCRUAL /
      ADJ / MR_CLAIM of the same reserve and months that the ledger rows replace, and
      ``delta`` = posted − computed = the change in the reserve balance from those months on.

    Lines with an ``Approved`` column that is not yes/true are skipped (when the column exists).
    Approving does not clear differences: reconcile() keeps flagging them.
    """
    ledger: list[dict] = []
    for r in _lower(invoice_lines):
        if "approved" in r and not _yes(r.get("approved")):
            continue
        y, m = _n(r.get("year")), _n(r.get("month"))
        amt = _n(r.get("amount"))
        lid, eid, uid = _s(r.get("lease_id")), _s(r.get("event_id")), _s(r.get("unit_id"))
        if y is None or m is None or amt is None or not lid or not eid:
            continue
        lt = _s(r.get("line_type")).upper()
        if lt == "MR":
            typ = "Accrual" if amt >= 0 else "Claim"
        elif lt == "ADJUSTMENT":
            typ = "Adjustment"
        else:
            continue
        ref = f"{_s(r.get('invoice_no')) or _s(r.get('doc_id'))}/{_s(r.get('line_no'))}"
        ledger.append({"Lease_ID": lid, "Event_ID": eid, "Unit_ID": uid,
                       "Date": f"{int(y):04d}-{int(m):02d}-01", "Type": typ, "Reference": ref,
                       "Amount": abs(amt) if typ == "Claim" else amt, "Currency": _s(r.get("currency")),
                       "Notes": "from approved invoice"})

    calc = _calc_rows(cashflows) if cashflows is not None else []
    changes: dict[tuple, dict] = {}
    for g in ledger:
        k = (g["Lease_ID"], g["Event_ID"], g["Unit_ID"])
        c = changes.setdefault(k, {"lease_id": k[0], "event_id": k[1], "unit_id": k[2], "posted": 0.0,
                                   "computed": None, "delta": None, "months": set(), "types": set()})
        c["posted"] += -g["Amount"] if g["Type"] == "Claim" else g["Amount"]
        c["months"].add(g["Date"][:7])
        c["types"].add({"Accrual": "MR", "Claim": "Claim", "Adjustment": "Adjustment"}[g["Type"]])
    for (lid, eid, uid), c in changes.items():
        if cashflows is not None:
            sel = [x for x in calc if x["lease_id"] == lid and x["event_id"] == eid
                   and (not uid or x["unit_id"] == uid)
                   and f"{x['year']:04d}-{x['month']:02d}" in c["months"] and x["line_type"] in c["types"]]
            c["computed"] = _r2(sum(x["amount"] for x in sel))
            c["delta"] = _r2(c["posted"] - c["computed"])
        c["posted"] = _r2(c["posted"])
        c["months"] = sorted(c["months"])
        c["types"] = sorted(c["types"])
    return list(changes.values()), ledger
