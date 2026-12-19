"""
Invoice Controlling (docs/finance/specs/cashflow_by_asset.md §9): one lease's invoices checked
line by line against our estimate.

* ``Control(ds, proj, lease_id)`` — the lease's estimates: the per-asset cash flow (Combined) run
  WITHOUT MR_Ledger and Invoice_Lines, so an approved amount never becomes its own estimate (past
  months = utilisation × rate in force; the status month includes the Gap). Columns = the lease's
  rates (``rate_label`` exactly as the cash-flow route) + Rent.
* ``Control.candidates(month)`` — the rate list handed to the extraction model (§9.2).
* ``match_lines(lines, control, …)`` — the deterministic post-check of the model's pick: serial,
  then position, then quantity unit; a failed check or two candidates left → not assigned.
* ``grid(control, category, lines, docs, frm, to)`` — months × columns, each cell with estimate,
  invoiced, difference, flag (``engine.flag_difference``), status and explanation (§9.3, §9.4).

Pure: never writes; never raises on absent finance data (``Control.ok`` is False → idle grid).
"""
from __future__ import annotations

import re

import pandas as pd

from fleet_erp.financial import cashflow_asset as ca
from fleet_erp.financial import engine as fe
from fleet_erp.financial.labels import legacy_key, rate_label
from fleet_erp.store import invoices as inv

CATEGORIES = ("rent", "maintenance", "claims")
RENT = "Rent"
_EST_TYPES = {"MR_ACCRUAL", "GAP"}
_RENT_TYPES = {"RENT", "RENT_REDUCTION"}
_s, _num = ca._s, ca._num
MINUS = "−"


def _ms(v) -> pd.Timestamp | None:
    return ca._month(v)


def _ymd(t) -> str | None:
    return ca._ymd(t)


_MONTH_NAMES = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
                "november", "december"]
_MONTHS = {**{n[:3]: i for i, n in enumerate(_MONTH_NAMES, 1)}, **{n: i for i, n in enumerate(_MONTH_NAMES, 1)},
           "sept": 9}
MONTH_HELP = "month must be YYYY-MM (e.g. 2026-10); also accepted: Oct 2026, October 2026, 10/2026, Oct-26"


def parse_month(v) -> pd.Timestamp | None:
    """A month typed by the user → its first day; None when blank. Accepts YYYY-MM, YYYY-MM-DD (time
    allowed), YYYY/MM, MM/YYYY, MM-YYYY, "Oct 2026", "October 2026", "Oct-2026", "Oct-26", "Oct 26"
    (two-digit year = 20yy). Anything else (e.g. "26-10", "10/26") → ValueError(MONTH_HELP): never a guess."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, pd.Timestamp):
        return v.normalize().replace(day=1)
    t = str(v).strip()
    if not t:
        return None
    y = mo = None
    m_ = re.fullmatch(r"(\d{4})[-/](\d{1,2})(?:[-/](\d{1,2})(?:[T ][0-9:.+Z-]*)?)?", t)
    if m_:
        y, mo = int(m_.group(1)), int(m_.group(2))
        if m_.group(3) is not None:
            try:
                pd.Timestamp(y, mo, int(m_.group(3)))
            except ValueError:
                raise ValueError(MONTH_HELP)
    else:
        m_ = re.fullmatch(r"(\d{1,2})[/.-](\d{4})", t)
        if m_:
            mo, y = int(m_.group(1)), int(m_.group(2))
        else:
            m_ = re.fullmatch(r"([A-Za-z]{3,9})\.?[\s'’-]*(\d{4}|\d{2})", t)
            if m_:
                mo = _MONTHS.get(m_.group(1).lower())
                y = int(m_.group(2))
                y = 2000 + y if y < 100 else y
    if y is None or mo is None or not 1 <= mo <= 12 or not 1900 <= y <= 2200:
        raise ValueError(MONTH_HELP)
    return pd.Timestamp(y, mo, 1)


def _fmt(x: float, sign: bool = True) -> str:
    x = fe.r2(x)
    txt = f"{abs(x):,.2f}"
    if x < 0:
        return MINUS + txt
    return ("+" + txt) if sign and x > 0 else txt


def line_month(ln: dict) -> pd.Timestamp | None:
    y, m = _num(ln.get("Year")), _num(ln.get("Month"))
    if y is None or m is None or not 1 <= int(m) <= 12:
        return None
    return pd.Timestamp(int(y), int(m), 1)


def _est_dataset(ds):
    from fleet_erp.ingestion.loader import Dataset
    sheets = getattr(ds, "sheets", None)
    if sheets is None:
        sheets = dict(ds)
    return Dataset(sheets={k: v for k, v in sheets.items() if k not in ("Invoice_Lines", "MR_Ledger")})


# ───────────────────────── estimates of one lease ─────────────────────────

class Control:
    def __init__(self, ds, proj, lease_id: str):
        self.lease_id = _s(lease_id)
        self.ok = False
        self.lease = None
        self.columns: list[dict] = []
        self.rent: bool = False
        self.est: dict[tuple, dict] = {}
        self.claims: dict[tuple, dict] = {}         # (claim month, rate_label) → computed claim
        self.visits: dict[str, dict] = {}
        self.claim_basis: dict[tuple, dict] = {}   # (claim month, rate_label) → balance / cost / cap of the claim
        self.control_from = None                   # months before it: never "awaiting invoice" (set by grid)
        self.status_month = None
        self.issues: list = []
        if ds is None:
            return
        try:
            self._build(ds, proj)
        except Exception as exc:                       # never raise on finance data
            self.ok = False
            self.issues.append(["ERROR", f"Invoice Controlling: {exc}"])

    def _build(self, ds, proj):
        ds_e = _est_dataset(ds)
        if not ca._active(ds_e):
            return
        cache: dict = {}
        res = ca.mode_result(ds_e, proj, "combined", cache)
        fm, ctx = res.model, res.ctx
        if ctx is None or fm is None:
            return
        lease = next((l for l in fm.leases if l["lease_id"] == self.lease_id), None)
        if lease is None:
            return
        self.ds, self.fm, self.ctx, self.lease = ds_e, fm, ctx, lease
        kind = _s(lease.get("asset_kind")).upper()
        cf = ca.cashflow_by_asset(ds_e, proj, lease["asset_id"], kind if kind in ca.KINDS else None,
                                  "combined", cache=cache)
        self.issues = cf.get("issues") or []
        self.fleet = ca._Fleet(ds_e, ctx, fm)
        self.status_month = ctx.as_of_month
        self.lines = [x for x in cf["lines"] if x["lease_id"] == self.lease_id]
        self.ok = True
        self.event_names = self._event_names(ds_e)
        self.moves = self._movements(ds_e)
        cols: dict[str, dict] = {}
        for x in self.lines:
            t = x["line_type"]
            if t in _RENT_TYPES:
                self.rent = True
                self._add(x, RENT)
            elif t in _EST_TYPES:
                lab = x["rate_label"]
                c = cols.get(lab)
                if c is None:
                    c = cols[lab] = self._column(x)
                if not c["basis"] and x.get("quantity_unit"):
                    c["basis"] = x["quantity_unit"]
                self._add(x, lab)
        self.columns = sorted(cols.values(), key=self._col_order)
        # computed claims of the visits (spec §5): the reference of a maintenance claim invoice
        self.visits = {v["visit_id"]: v for v in cf.get("visits") or []}
        for x in self.lines:
            if x["line_type"] == "MR_CLAIM" and x.get("visit_id"):
                e = self.claims.setdefault((x["month"], x["rate_label"]),
                                           {"estimate": 0.0, "visits": [], "source": x["source"]})
                e["estimate"] = fe.r2(e["estimate"] + abs(x["amount"]))
                if x["visit_id"] not in e["visits"]:
                    e["visits"].append(x["visit_id"])
        self._claim_bases(res)

    def _claim_bases(self, res) -> None:
        """What each computed claim was limited by (engine detail ``claim_basis``), by claim cell."""
        lab_of = {(x["month"], _s(x.get("event_id")), _s(x.get("visit_id"))): x["rate_label"]
                  for x in self.lines if x["line_type"] == "MR_CLAIM" and x.get("visit_id")}
        df = getattr(res, "lines", None)
        if df is None or df.empty or "claim_basis" not in df.columns:
            return
        sel = df[(df["type"] == "MR_CLAIM") & (df["lease_id"].astype(str) == self.lease_id)]
        for r in sel.to_dict("records"):
            b = r.get("claim_basis")
            if not isinstance(b, dict):
                continue
            k = (_ymd(_ms(r["month"])), _s(r.get("event_id")), _s(r.get("visit_id")))
            lab = lab_of.get(k)
            if lab is None:
                continue
            cur = self.claim_basis.get((k[0], lab))
            if cur is None:
                self.claim_basis[(k[0], lab)] = dict(b)
            elif b.get("cost") is not None:             # LLP parts: one cost per part, one balance
                cur["cost"] = fe.r2((cur.get("cost") or 0.0) + b["cost"])
                cur["cost_left"] = fe.r2((cur.get("cost_left") or 0.0) + (b.get("cost_left") or 0.0))

    # ── columns ──
    def _lev(self, event_id, unit_id):
        levs = [v for v in self.fm.lease_events if v["lease_id"] == self.lease_id and v["event_id"] == event_id
                and v["unit_id"] in (unit_id, "") and fe.is_mr_rate(v)]
        levs.sort(key=lambda v: 0 if v["unit_id"] == unit_id else 1)
        return levs[0] if levs else None

    def _column(self, x: dict) -> dict:
        uid, eid = x["unit_id"], x["event_id"]
        lev = self._lev(eid, uid)
        kind = self.fleet.kind(uid or "") or ""
        cov = fe.covers(lev) if lev else []
        basis = x.get("quantity_unit") or (fe._QTY_UNIT.get(lev["basis"]) if lev else None)
        lab = x["rate_label"]
        rest = lab[len(eid):].strip() if eid and lab.startswith(eid) else ""
        nice = lab if (not rest or rest.startswith("·")) else f"{eid} · {rest}"
        return {"key": lab, "rate_label": lab, "label": nice, "event_id": eid,
                "event_name": self.event_names.get((eid or "").upper()) or eid, "unit_id": uid,
                "serial": x["serial"], "unit_kind": "AIRFRAME" if kind in ("AIRFRAME", "AIRCRAFT") else kind or None,
                "position": self._static_position(uid), "basis": basis, "currency": x["currency"],
                "covers": cov}

    def _col_order(self, c: dict):
        if c["covers"]:
            g = 6
        elif c["unit_kind"] == "AIRFRAME" or c["unit_id"] == self.lease["asset_id"]:
            g = 0
        elif c["unit_kind"] == "ENGINE":
            g = {"LH": 1, "RH": 2}.get(c["position"] or "", 3)
        elif c["unit_kind"] == "APU":
            g = 4
        else:
            g = 5
        return (g, c["unit_id"] or "", c["rate_label"])

    def column(self, label: str) -> dict | None:
        if _nl(label) == _nl(RENT):
            return self.rent_column() if self.rent else None
        hit = next((c for c in self.columns if _nl(c["rate_label"]) == _nl(label)), None)
        if hit is None and label:
            # a Rate_Label stored in the earlier wording ("PRSV ESN 900111"): same event and serial
            from fleet_erp.financial.labels import legacy_key
            k = legacy_key(label)
            if k is not None:
                cands = [c for c in self.columns if _s(c["event_id"]) == k[0] and k[1] in (_s(c["unit_id"]), _s(c["serial"]))]
                hit = cands[0] if len(cands) == 1 else None
        return hit

    def rent_column(self) -> dict:
        cur = next((x["currency"] for x in self.lines if x["line_type"] == "RENT"), self.lease["currency"])
        return {"key": RENT, "rate_label": RENT, "label": RENT, "event_id": None, "event_name": RENT,
                "unit_id": self.lease["asset_id"], "serial": self.fleet.serial(self.lease["asset_id"], self.lease),
                "unit_kind": None, "position": None, "basis": "MONTH", "currency": cur, "covers": []}

    @staticmethod
    def _event_names(ds) -> dict:
        out = {}
        ev = ds.get("Events")
        if ev is not None and not ev.empty and "Event_ID" in ev.columns:
            for r in ev.to_dict("records"):
                e = _s(r.get("Event_ID")).upper()
                n = _s(r.get("Event_Name")) or _s(r.get("Event")) or _s(r.get("Description"))
                if e and n and e not in out:
                    out[e] = n
        return out

    # ── positions (Unit_Movements in that month, else Fleet) ──
    @staticmethod
    def _movements(ds) -> list[dict]:
        from fleet_erp.financial.provisions import norm_position
        mv = ds.get("Unit_Movements")
        out = []
        if mv is None or mv.empty or "Unit_ID" not in mv.columns:
            return out
        for r in mv.to_dict("records"):
            on = pd.to_datetime(r.get("Installed_Date"), errors="coerce")
            off = pd.to_datetime(r.get("Removed_Date"), errors="coerce")
            if pd.isna(on):
                continue
            out.append({"unit_id": _s(r.get("Unit_ID")), "tail": _s(r.get("Tail")),
                        "position": norm_position(r.get("Position")), "on": on, "off": None if pd.isna(off) else off})
        return out

    def _static_position(self, uid) -> str | None:
        for t, a in self.fleet.aircraft.items():
            for u, p in a["units"]:
                if u == uid and p in ("LH", "RH", "APU"):
                    return p
        return None

    def position(self, uid, month) -> str | None:
        if not uid:
            return None
        m = _ms(month)
        if m is not None:
            end = m + pd.offsets.MonthEnd(0)
            hits = [x for x in self.moves if x["unit_id"] == uid and x["on"] <= end
                    and (x["off"] is None or x["off"] >= m) and x["position"] in ("LH", "RH", "APU")]
            if hits:
                return max(hits, key=lambda x: x["on"])["position"]
        return self._static_position(uid)

    def closed(self, month) -> bool:
        """The month has ended by the data's As_Of_Date (an invoice is due for it)."""
        m = _ms(month)
        return m is not None and (m + pd.offsets.MonthEnd(0)).normalize() <= pd.Timestamp(self.ctx.as_of).normalize()

    def claim_month(self, label: str, month) -> str | None:
        """Claim month of the visit a claim invoice line (rate, month) refers to: the latest visit of
        that reserve started on or before the month."""
        m = _ms(month)
        best = None
        for (cm, lab), e in self.claims.items():
            if lab != label:
                continue
            for vid in e["visits"]:
                v = self.visits.get(vid) or {}
                start = _ms(v.get("start")) or _ms(cm)
                if m is not None and start <= m and (best is None or start > best[0]):
                    best = (start, cm)
        return best[1] if best else None

    # ── estimates ──
    def _add(self, x: dict, label: str) -> None:
        e = self.est.setdefault((x["month"], label), {"estimate": 0.0, "quantity": None, "quantity_unit": None,
                                                       "rate": None, "source": None, "reduction": 0.0})
        e["estimate"] = fe.r2(e["estimate"] + x["amount"])
        if x["line_type"] == "RENT_REDUCTION":
            e["reduction"] = fe.r2(e["reduction"] + x["amount"])
            return
        if x["quantity"] is not None:
            e["quantity"] = round((e["quantity"] or 0.0) + x["quantity"], 6)
            e["quantity_unit"] = e["quantity_unit"] or x["quantity_unit"]
        if x["line_type"] in ("MR_ACCRUAL", "RENT") and x["rate"] is not None:
            e["rate"] = x["rate"]
        if x["line_type"] in ("MR_ACCRUAL", "RENT") or e["source"] is None:
            e["source"] = x["source"]
        if "estimated" in (x.get("flags") or []):          # no utilisation entered: estimated from the projection
            e["no_utilisation_estimate"] = True

    def estimate(self, month, label: str) -> dict | None:
        m = _ymd(_ms(month))
        return self.est.get((m, label))

    def months(self, last_invoiced=None) -> list[pd.Timestamp]:
        """Record start (Record_From, else delivery) month → the later of the status month and the last
        invoiced month (§9.1)."""
        if not self.ok:
            return []
        a, rdl = _ms(self.lease.get("record_start") or self.lease["delivery"]), _ms(self.lease["redelivery"])
        b = min(self.status_month, rdl) if rdl is not None else self.status_month
        if last_invoiced is not None and last_invoiced > b:
            b = last_invoiced
        return list(pd.date_range(a, b, freq="MS")) if b >= a else []

    def prev_rate(self, month, label: str) -> float | None:
        """Rate before the latest escalation step ≤ month (R_prev, §9.4), or None."""
        m = _ms(month)
        e = self.estimate(m, label)
        if m is None or e is None or e["rate"] is None:
            return None
        if label == RENT:
            rates = sorted(((pd.Timestamp(k[0]), v["rate"]) for k, v in self.est.items()
                            if k[1] == RENT and v["rate"] is not None and pd.Timestamp(k[0]) < m), reverse=True)
            for _mm, r in rates:
                if abs(r - e["rate"]) > 1e-9:
                    return r
            return None
        col = self.column(label)
        lev = self._lev(col["event_id"], col["unit_id"]) if col else None
        if lev is None:
            return None
        f_m = fe._factor(lev, self.lease, m)
        if not f_m:
            return None
        mm = m
        for _ in range(600):
            mm = mm - pd.offsets.MonthBegin(1)
            f = fe._factor(lev, self.lease, mm)
            if abs(f - f_m) > 1e-12:
                return e["rate"] * f / f_m
        return None

    # ── candidates for the extraction model (§9.2) ──
    def candidates(self, month=None) -> list[dict]:
        if not self.ok:
            return []
        m = _ms(month) or self.status_month
        out = []
        cols = ([self.rent_column()] if self.rent else []) + self.columns
        for c in cols:
            e = self.estimate(m, c["rate_label"]) or {}
            out.append({"candidate_id": c["rate_label"], "rate_label": c["rate_label"], "event_id": c["event_id"],
                        "event_name": c["event_name"], "unit_id": c["unit_id"], "serial": c["serial"],
                        "unit_kind": c["unit_kind"],
                        "position": self.position(c["unit_id"], m) if c["unit_kind"] in ("ENGINE", "APU") else None,
                        "basis": c["basis"], "covers": c["covers"], "currency": c["currency"],
                        "rate_in_force": e.get("rate"), "estimate_quantity": e.get("quantity"),
                        "estimate_amount": e.get("estimate")})
        return out

    def unit_serials(self) -> set[str]:
        """Serials of engines / APU / components known to the database (a serial printed on a line
        must be the matched rate's)."""
        out = set()
        for a in self.fleet.aircraft.values():
            out |= {u for u, _p in a["units"]}
        comp = self.ds.get("Components")
        if comp is not None and not comp.empty:
            for c in ("Component_ID", "Unit_ID"):
                if c in comp.columns:
                    out |= {_s(v) for v in comp[c] if _s(v)}
        out |= {c["unit_id"] for c in self.columns if c["unit_kind"] not in ("AIRFRAME", None) and c["unit_id"]}
        return {s for s in out if s}


# ───────────────────────── matching (§9.2) ─────────────────────────

_POS_RX = re.compile(r"(?:#\s*|\bNO\.?\s*|\bNR\.?\s*|\bPOS(?:ITION)?\.?\s*|\bENG(?:INE)?\.?\s*#?\s*)([1-4])\b")


def text_positions(text: str) -> set[str]:
    t = _s(text).upper()
    out = set()
    for m in _POS_RX.finditer(t):
        out.add({"1": "LH", "2": "RH"}.get(m.group(1), "#" + m.group(1)))
    if re.search(r"\b(LH|LEFT)\b", t):
        out.add("LH")
    if re.search(r"\b(RH|RIGHT)\b", t):
        out.add("RH")
    return out


_APUH_RX = re.compile(r"\bAPU\s*(?:HRS?|HOURS?|H)\b|\bAPUH\b|\bAPU_HR\b")


def text_bases(text: str) -> set[str]:
    """Quantity-unit words → bases: EFH / FH / flight hours → FH; HRS / hours → FH or APUH; APU HRS →
    APUH; CYC / cycles / FC → FC; month / monthly → MONTH."""
    t = " " + _s(text).upper() + " "
    out = set()
    if _APUH_RX.search(t):
        out.add("APUH")
        t = _APUH_RX.sub(" ", t)
    if re.search(r"\bE?FHS?\b|\bFLIGHT\s*HOURS?\b|\bFLT\s*HRS?\b", t):
        out.add("FH")
    if re.search(r"\bHRS?\b|\bHOURS?\b", t):
        out |= {"FH", "APUH"}
    if re.search(r"\bCYC(?:LE)?S?\b|\bE?FCS?\b", t):
        out.add("FC")
    if re.search(r"\bMONTH(?:LY|S)?\b|\bMTHS?\b", t):
        out.add("MONTH")
    return out


def text_serials(text: str, serials: set[str]) -> set[str]:
    t = _s(text).upper()
    out = set()
    for s in serials:
        su = s.upper()
        if re.search(r"(?<![0-9A-Z])(?:E?SN|S/N)?[:#\s-]*" + re.escape(su) + r"(?![0-9A-Z])", t):
            out.add(s)
    return out


def _nl(label) -> str:
    """Label compare: case, spaces and the display dot ("PRSV · ESN 1" = "PRSV ESN 1") ignored."""
    return re.sub(r"[\s\u00b7]+", " ", _s(label)).strip().lower()


def _line_text(ln: dict) -> str:
    return " ".join(x for x in (_s(ln.get("Description")) or _s(ln.get("Notes")), _s(ln.get("Quantity_Unit"))) if x)


def match_line(ln: dict, cands: list[dict], serials: set[str]) -> dict:
    """{rate_label | None, confidence, note} for one extracted line."""
    lt = _s(ln.get("Line_Type")) or "Other"
    if lt == "Other":
        return {"rate_label": None, "confidence": 0.0, "note": "other charge (no rate)"}
    by_label = {_nl(c["rate_label"]): c for c in cands}
    if lt == "Rent":
        c = by_label.get(_nl(RENT))
        return ({"rate_label": RENT, "confidence": 1.0, "note": "rent"} if c else
                {"rate_label": None, "confidence": 0.0, "note": "the lease has no rent"})
    mr = [c for c in cands if c["rate_label"] != RENT]
    prop = by_label.get(_nl(ln.get("Rate_Label")))
    if prop is None and _s(ln.get("Rate_Label")):
        # a label in the earlier wording ("PRSV ESN 900111") or another position text: event + serial
        k = legacy_key(_s(ln.get("Rate_Label")))
        if k is not None:
            hit = [c for c in mr if _s(c["event_id"]).upper() == k[0].upper() and k[1] in (_s(c["unit_id"]), _s(c["serial"]))]
            prop = hit[0] if len(hit) == 1 else None
    if prop is not None and prop["rate_label"] == RENT:
        prop = None
    if prop is None and _s(ln.get("Event_ID")):
        eid, uid = _s(ln.get("Event_ID")).upper(), _s(ln.get("Unit_ID"))
        hit = [c for c in mr if _s(c["event_id"]).upper() == eid and (not uid or uid in (c["unit_id"], c["serial"]))]
        prop = hit[0] if len(hit) == 1 else None
        if prop is None and len(hit) > 1:              # narrow by serial / position / basis in the wording (P2-3)
            text = _line_text(ln)
            found, poss, bases = text_serials(text, serials), text_positions(text), text_bases(text)
            left = [c for c in hit if (not found or ({c["unit_id"], c["serial"]} & found))
                    and (not poss or c["position"] in poss) and (not bases or not c["basis"] or c["basis"] in bases)]
            if (found or poss) and len(left) == 1:
                c = left[0]
                if found:
                    return {"rate_label": c["rate_label"], "confidence": 1.0, "note": f"serial {', '.join(sorted(found))}"}
                return {"rate_label": c["rate_label"], "confidence": 0.95, "note": f"position {c['position']}"}
            pool = left or hit
            tags = ", ".join(c["position"] or c["serial"] or c["rate_label"] for c in pool)
            return {"rate_label": None, "confidence": 0.0,
                    "note": f"{len(pool)} {_s(ln.get('Event_ID'))} rates fit ({tags}) — pick one"}
    if prop is None:
        return {"rate_label": None, "confidence": 0.0, "note": "not recognised — assign it"}
    text = _line_text(ln)
    found = text_serials(text, serials)
    aliases = {prop["unit_id"], prop["serial"]} - {None, ""}
    if found:
        if prop["unit_kind"] in ("AIRFRAME", None) or (found - aliases):
            return {"rate_label": None, "confidence": 0.0,
                    "note": f"serial {', '.join(sorted(found))} in the text is not {prop['rate_label']}'s"}
    poss = text_positions(text)
    if poss and prop["position"] and poss != {prop["position"]}:
        return {"rate_label": None, "confidence": 0.0,
                "note": f"position {', '.join(sorted(poss))} in the text is not {prop['rate_label']}'s ({prop['position']})"}
    bases = text_bases(text)
    if bases and prop["basis"] and prop["basis"] not in bases:
        return {"rate_label": None, "confidence": 0.0,
                "note": f"quantity unit ({', '.join(sorted(bases))}) is not {prop['rate_label']}'s basis ({prop['basis']})"}
    if found:
        return {"rate_label": prop["rate_label"], "confidence": 1.0, "note": f"serial {', '.join(sorted(found))}"}
    if poss and prop["position"]:
        return {"rate_label": prop["rate_label"], "confidence": 0.95, "note": f"position {prop['position']}"}
    left = [c for c in mr if _s(c["event_id"]).upper() == _s(prop["event_id"]).upper()
            and (not bases or not c["basis"] or c["basis"] in bases)]
    if len(left) > 1:
        return {"rate_label": None, "confidence": 0.0,
                "note": "ambiguous: " + ", ".join(c["rate_label"] for c in left)}
    return {"rate_label": prop["rate_label"], "confidence": 0.9, "note": f"the lease's only {prop['event_id']} rate"}


# ───────────────────────── other names for a rate (alignment 2026-12-18) ─────────────────────────
# Lessors word the same reserve differently ("Engine Refurbishment" = PRSV). A line's wording is
# matched to an event of the lease by (1) the names the user taught by assigning a line (Config rows
# "Invoice_Alias: <wording>" = Event_ID), then (2) the usual industry names below, then (3) the event's
# own id / name printed in the wording.
ALIAS_PREFIX = "Invoice_Alias:"
_ALIAS_MONTHS = r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"


def alias_key(text) -> str:
    """The wording without serials, numbers, positions, months and punctuation: 'Engine Refurbishment
    #2 ESN V13105 Nov-26' → 'engine refurbishment'. Years in a structural name stay ('12 Year
    Structural' → '12 year structural', '12Y' → '12 year')."""
    t = " " + _s(text).lower() + " "
    keep: list[str] = []

    def hold(m):
        keep.append(m.group(1))
        return f" qqyear{chr(97 + len(keep) - 1)} "
    t = re.sub(r"\b(\d+)\s*-?\s*(?:y|yr|yrs|year|years)\b", hold, t)
    t = re.sub(r"\b(e?sn|s/n|msn|serial|no\.?|nr\.?|pos(?:ition)?|lh|rh|left|right)\b", " ", t)
    t = re.sub(r"\b(" + _ALIAS_MONTHS + r")\b", " ", t)
    t = re.sub(r"\b[a-z]*\d[\w/-]*", " ", t)                     # serials, dates, amounts
    t = re.sub(r"[^a-z ]+", " ", t)
    t = re.sub(r"qqyear([a-z])", lambda m: f"{keep[ord(m.group(1)) - 97]} year", t)
    return re.sub(r"\s+", " ", t).strip()


def learned_aliases(ds) -> dict[str, str]:
    """{alias_key: Event_ID} from Config rows 'Invoice_Alias: …'."""
    out: dict[str, str] = {}
    cfg = ds.get("Config") if ds is not None and hasattr(ds, "get") else None
    if cfg is None or getattr(cfg, "empty", True) or "Setting" not in cfg.columns:
        return out
    for _, r in cfg.iterrows():
        k = _s(r.get("Setting"))
        if k.lower().startswith(ALIAS_PREFIX.lower()) and _s(r.get("Value")):
            out[alias_key(k[len(ALIAS_PREFIX):])] = _s(r.get("Value"))
    return out


_ENGINE_SV = re.compile(r"\b(refurb\w*|overhaul\w*|restoration|performance|perf|shop visit|sv|prsv|epr|esv)\b")


def _industry_events(key: str, events: list[tuple[str, str]]) -> list[str]:
    """Event ids of the lease (id, name) that the usual industry wording names."""
    ids = [e for e, _n in events]
    up = {e.upper(): e for e in ids}

    def pick(pred):
        return [e for e, n in events if pred(e.upper(), _s(n).upper())]
    if re.search(r"\bllp\b|life\s*limited", key):
        return pick(lambda e, n: e.startswith("LLP") or "LIFE LIMITED" in n)
    if re.search(r"\bapu\b|auxiliary power", key):
        return pick(lambda e, n: e.startswith("APU") or "APU" in n)
    if re.search(r"landing gear|\bldg\b|\blg\b|undercarriage", key):
        return pick(lambda e, n: "LANDING" in e or e in ("LG", "LDG") or "LANDING GEAR" in n)
    y = re.search(r"\b(\d+) year\b", key)
    if y:
        n0 = y.group(1)
        return pick(lambda e, n: re.fullmatch(r"C?" + n0 + r"\s*-?\s*Y(R|EAR)?S?", e) is not None
                    or re.search(r"\b" + n0 + r"\s*-?\s*(Y|YR|YEAR)", n) is not None)
    if re.search(r"\b(engine|eng)\b", key) or _ENGINE_SV.search(key):
        if _ENGINE_SV.search(key) or re.search(r"\bmaintenance reserve|\breserve\b", key):
            hit = pick(lambda e, n: e in ("PRSV", "EPR", "ESV", "ENG_SV", "ENGINE_SV") or "RESTORATION" in n
                       or "PERFORMANCE" in n or ("ENGINE" in n and "SHOP" in n))
            if hit:
                return hit
    if re.search(r"\bairframe\b|heavy (check|maintenance)", key):
        return pick(lambda e, n: "AIRFRAME" in n or e in ("AF", "AIRFRAME"))
    words = set(key.split())
    return [up[w.upper()] for w in words if w.upper() in up]


def alias_event(ln: dict, cands: list[dict], learned: dict | None = None) -> tuple[str | None, str]:
    """(Event_ID, how) of the lease's rates that a line's wording names, or (None, "")."""
    text = _s(ln.get("Description")) or _s(ln.get("Notes"))
    key = alias_key(text)
    if not key:
        return None, ""
    events: dict[str, str] = {}
    for c in cands:
        if c["rate_label"] != RENT and _s(c["event_id"]):
            events.setdefault(_s(c["event_id"]), _s(c.get("event_name")))
    if not events:
        return None, ""
    lk = (learned or {}).get(key)
    if lk:
        hit = [e for e in events if e.upper() == lk.upper()]
        if hit:
            return hit[0], f"'{text}' = {hit[0]} (taught)"
    hits = _industry_events(key, list(events.items()))
    if len(hits) == 1:
        return hits[0], f"'{text}' = {hits[0]}"
    return None, ""


def _by_order(lines: list[dict], control) -> None:
    """Several lines of one event with no serial or position each (e.g. 'Engine Refurbishment' twice,
    one per engine): when the count equals the lease's rates of that event, line order gives LH then
    RH (then the rest by serial). Marked as an assumption to check."""
    groups: dict = {}
    for i, ln in enumerate(lines):
        res = ln.get("match") or {}
        if ln.get("Rate_Label") or not _s(res.get("event_id")) or "pick one" not in _s(res.get("note")):
            continue
        groups.setdefault((_s(res.get("event_id")).upper(), _ymd(line_month(ln))), []).append(i)
    for (eid, ym), idx in groups.items():
        cands = [c for c in control.candidates(ym) if _s(c["event_id"]).upper() == eid]
        if len(idx) < 2 or len(idx) != len(cands):
            continue
        order = {"LH": 0, "RH": 1}
        cands = sorted(cands, key=lambda c: (order.get(c["position"] or "", 9), _s(c["serial"])))
        for i, c in zip(idx, cands):
            ln = lines[i]
            ln.update({"Event_ID": c["event_id"], "Unit_ID": c["unit_id"], "Rate_Label": c["rate_label"],
                       "Allocation": "allocated" if line_month(ln) is not None else "unallocated",
                       "Allocation_Confidence": 0.6})
            ln["match"] = {"rate_label": c["rate_label"], "confidence": 0.6,
                           "note": f"by line order ({c['position'] or c['serial']}) — check"}


def _set_month(ln: dict, default_month=None, invoice_date=None):
    m = line_month(ln) or _ms(default_month)
    idate = pd.to_datetime(invoice_date, errors="coerce") if invoice_date else None
    if m is None and idate is not None and not pd.isna(idate):
        m = pd.Timestamp(idate.year, idate.month, 1)
    if m is not None:
        ln["Year"], ln["Month"] = m.year, m.month
    return m


DOC_TYPES = ("invoice", "credit_note", "debit_note")
DOC_TYPE_LABEL = {"invoice": "Invoice", "credit_note": "Credit note", "debit_note": "Debit note"}


def doc_type_of(ln: dict) -> str:
    t = _s(ln.get("Doc_Type")).lower()
    return t if t in DOC_TYPES else "invoice"


def tag_lines(lines: list[dict], category: str | None = None, doc_type: str | None = None,
              refers_to: str | None = None) -> list[dict]:
    """Mark each line with its document's type / the invoice it refers to / its category, and give the
    amounts the cash-flow sign (+ = cash out for the lessee):
    * claims (reimbursement of a shop visit = cash in): invoice / debit note → negative; credit note →
      positive (it reduces the claim);
    * rent / maintenance reserves: credit note → negative; invoice / debit note as printed."""
    dt = doc_type if doc_type in DOC_TYPES else "invoice"
    out = []
    for ln in lines:
        ln = dict(ln)
        ln["Doc_Type"] = dt
        if refers_to:
            ln["Refers_To"] = refers_to
        lt = _s(ln.get("Line_Type")) or "Other"
        a = _num(ln.get("Amount"))
        if lt == "MR" and category in ("maintenance", "claims"):
            ln["Category"] = category
        if lt == "Other":                       # interest, fees …: never rent or reserves (P1-10)
            ln["Category"] = "other"
        if a is not None and lt in ("MR", "Rent", "Adjustment", "EOL"):
            if lt == "MR" and category == "claims":
                ln["Amount"] = abs(a) if dt == "credit_note" else -abs(a)
            elif dt == "credit_note":
                ln["Amount"] = -abs(a)
        out.append(ln)
    return out


def as_claims(lines: list[dict]) -> list[dict]:
    """A maintenance-claim invoice: its MR lines are money back to the lessee (cash in) → stored
    negative, as the cash flow and MR_Ledger (a negative MR line posts a Claim)."""
    return tag_lines(lines, "claims", next((doc_type_of(x) for x in lines if _s(x.get("Doc_Type"))), None))


def doc_notes(category: str | None, doc_type: str | None = None, refers_to: str | None = None,
              file_hash: str | None = None, manual: bool = False) -> str:
    """Invoice Controlling facts kept in the document's Notes (no extra column needed)."""
    out = "Invoice Controlling" + (f" ({category})" if category else "")
    if doc_type and doc_type != "invoice":
        out += f" · {doc_type}"
    if refers_to:
        out += f" · refers to {refers_to}"
    if manual:
        out += " · entered by hand"
    if file_hash:
        out += f" · sha256 {file_hash}"
    return out


def doc_meta(d: dict) -> dict:
    n = _s(d.get("notes"))
    cat = re.search(r"Invoice Controlling \((rent|maintenance|claims)\)", n)
    dt = re.search(r"· (credit_note|debit_note)\b", n)
    ref = re.search(r"· refers to (\S+)", n)
    h = re.search(r"· sha256 ([0-9a-f]{16,64})", n)
    return {"category": cat.group(1) if cat else None, "doc_type": dt.group(1) if dt else "invoice",
            "refers_to": ref.group(1) if ref else None, "hash": h.group(1) if h else None,
            "manual": "· entered by hand" in n, "controlled": n.startswith("Invoice Controlling")}


def unassigned_lines(lines: list[dict], default_month=None, invoice_date=None, note: str = "") -> list[dict]:
    """Lines of an invoice whose lease is not known yet: month set, no lease / rate (the model's
    Rate_Label is kept as its proposal for when the lease is chosen)."""
    out = []
    for ln in lines:
        ln = dict(ln)
        m = _set_month(ln, default_month, invoice_date)
        ln.update({"Lease_ID": None, "Event_ID": None, "Allocation": "unallocated", "Allocation_Confidence": 0.0,
                   "Line_Type": _s(ln.get("Line_Type")) or "Other"})
        ln["match"] = {"rate_label": None, "confidence": 0.0,
                       "note": note or "lease not identified" + ("" if m is not None else "; no month")}
        out.append(ln)
    return out


def match_lines(lines: list[dict], control: Control, default_month=None, invoice_date=None) -> list[dict]:
    """Assign each extracted line to the lease: month (line's own, else the upload month, else the
    invoice date), rate (``match_line``), Event_ID / Unit_ID / Rate_Label, Allocation. Adds
    ``match`` = {rate_label, confidence, note} (not stored)."""
    out = []
    serials = control.unit_serials() if control.ok else set()
    learned = learned_aliases(control.ds) if control.ok else {}
    cache: dict = {}
    for ln in lines:
        ln = dict(ln)
        m = _set_month(ln, default_month, invoice_date)
        key = _ymd(m)
        if key not in cache:
            cache[key] = control.candidates(m) if control.ok else []
        how = ""
        lt0 = _s(ln.get("Line_Type")) or "Other"
        known = {_s(c["event_id"]).upper() for c in cache[key] if c["rate_label"] != RENT}
        if lt0 not in ("Rent", "Other") and not _s(ln.get("Rate_Label")) and _s(ln.get("Event_ID")).upper() not in known:
            eid, how = alias_event(ln, cache[key], learned)
            if eid:
                ln["Event_ID"] = eid
        res = match_line(ln, cache[key], serials)
        if how:
            res = {**res, "note": f"{how}; {res['note']}"}
        if not res["rate_label"] and _s(ln.get("Event_ID")):
            res = {**res, "event_id": _s(ln.get("Event_ID"))}     # for the line-order split below
        lt = _s(ln.get("Line_Type")) or "Other"
        ln["Line_Type"] = lt
        lab = res["rate_label"]
        ln["Lease_ID"] = control.lease_id                  # the invoice is on this lease
        if lab == RENT:
            ln.update({"Event_ID": None, "Unit_ID": None})
        elif lab:
            c = control.column(lab)
            ln.update({"Event_ID": c["event_id"], "Unit_ID": c["unit_id"]})
        else:
            ln.update({"Event_ID": None if lt != "Other" else ln.get("Event_ID")})
        ln["Rate_Label"] = lab
        ln["Allocation"] = "allocated" if (lab or lt == "Other") and m is not None else "unallocated"
        if m is None:
            res = {**res, "note": res["note"] + "; no month"}
        ln["Allocation_Confidence"] = res["confidence"]
        ln["match"] = res
        out.append(ln)
    if control.ok:
        _by_order(out, control)
    return out


# ───────────────────────── grid (§9.1, §9.3, §9.4) ─────────────────────────
# Board status of a cell (plan §5.3): awaiting_invoice (month closed, estimate, no invoice) | to_review |
# approved | approved_with_difference | rejected; "none" = nothing due (future month or no estimate).
BOARD_STATUSES = ("none", "awaiting_invoice", "to_review", "approved", "approved_with_difference", "rejected")


def line_category(ln: dict) -> str | None:
    """rent | maintenance (MR reserves, adjustments, EOL) | claims (MR < 0: reimbursement of a shop
    visit) | None (Other)."""
    lt = _s(ln.get("Line_Type")) or "Other"
    if lt == "Rent":
        return "rent"
    if lt == "MR":
        cat = _s(ln.get("Category")).lower()
        if cat in ("maintenance", "claims"):              # set at upload (a credit note keeps its category)
            return cat
        return "claims" if (_num(ln.get("Amount")) or 0.0) < 0 else "maintenance"
    if lt in ("Adjustment", "EOL"):
        return "maintenance"
    return None


def _rate_label_of(ln: dict, control: Control) -> str | None:
    lab = _s(ln.get("Rate_Label"))
    if lab and _nl(lab) != _nl(RENT) and control.column(lab) is not None:
        return control.column(lab)["rate_label"]
    eid, uid = _s(ln.get("Event_ID")), _s(ln.get("Unit_ID"))
    if not eid:
        return None
    want = control.fleet.label(uid or None, eid, control.lease)
    if control.column(want) is not None and _nl(want) != _nl(RENT):
        return control.column(want)["rate_label"]
    hit = [c for c in control.columns if c["event_id"] == eid and (not uid or uid in (c["unit_id"], c["serial"]))]
    if len(hit) == 1:
        return hit[0]["rate_label"]
    hit = [c for c in control.columns if c["event_id"] == eid]
    return hit[0]["rate_label"] if len(hit) == 1 else None


def cell_key(ln: dict, control: Control) -> tuple | None:
    """(category, month YYYY-MM-01, column) an invoice line lands in, or None (other lines). A claim
    lands in the claim month of the visit it refers to."""
    m = line_month(ln)
    if _s(ln.get("Lease_ID")) != control.lease_id or not inv.is_assigned(ln) or m is None:
        return None
    cat = line_category(ln)
    if cat == "rent":
        return ("rent", _ymd(m), RENT) if control.rent else None
    if _s(ln.get("Line_Type")) != "MR":
        return None
    lab = _rate_label_of(ln, control)
    if lab is None:
        return None
    if cat == "maintenance":
        return ("maintenance", _ymd(m), lab)
    cm = control.claim_month(lab, m)
    return ("claims", cm, lab) if cm else None


def cell_of(ln: dict, control: Control) -> str | None:
    k = cell_key(ln, control)
    return k[2] if k else None


def tab_of(ln: dict) -> str:
    return line_category(ln) or "maintenance"


def _other_reason(ln: dict) -> str:
    lt = _s(ln.get("Line_Type")) or "Other"
    if lt == "Other":
        return "other"
    if not inv.is_assigned(ln):
        return "not_assigned"
    if lt == "MR" and (_num(ln.get("Amount")) or 0) < 0:
        return "claim"
    return {"EOL": "eol", "Adjustment": "adjustment"}.get(lt, "not_assigned")


def _common(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    return vals[0] if all(abs(v - vals[0]) < 1e-9 for v in vals) else None


def explain(control: Control, month, label: str, est: dict | None, used: list[dict], invoiced: float) -> dict:
    """``_explain`` + the two rates side by side when the rate differs, so the review always shows the
    rate in force it compares with ("… · invoiced 5,689.00, rate in force 6,000.00")."""
    out = _explain(control, month, label, est, used, invoiced)
    r_i = _common([_num(x.get("Rate")) for x in used])
    r_c = est.get("rate") if est else None
    out["rate_invoiced"], out["rate_in_force"] = r_i, r_c
    if r_i is not None and r_c is not None and abs(r_i - r_c) > 0.005 and \
            ("rate" in out["text"].lower() or "escalation" in out["text"].lower()):
        out["text"] += f" · invoiced {r_i:,.2f}, rate in force {r_c:,.2f}"
    return out


def _explain(control: Control, month, label: str, est: dict | None, used: list[dict], invoiced: float) -> dict:
    """§9.4: utilisation part (Q_i − Q_c) × R_c, rate part (R_i − R_c) × Q_i, residual = rest."""
    estimate = est["estimate"] if est else 0.0
    diff = fe.r2(invoiced - estimate)
    qs = [_num(x.get("Quantity")) for x in used]
    q_i = fe.r2(sum(qs)) if qs and all(q is not None for q in qs) else None
    r_i = _common([_num(x.get("Rate")) for x in used])
    q_c = est.get("quantity") if est else None
    r_c = est.get("rate") if est else None
    if label == RENT:
        frac = q_c if q_c is not None else 1.0
        r_prev = control.prev_rate(month, RENT)
        if r_prev is not None:
            exp_prev = fe.r2(r_prev * frac + ((est or {}).get("reduction") or 0.0))
            if not fe.flag_difference(invoiced, exp_prev):
                rp = fe.r2(exp_prev - estimate)
                return {"category": "escalation_not_applied", "text": f"Escalation not applied (rate {_fmt(rp)})",
                        "utilisation_part": None, "rate_part": rp, "residual": fe.r2(diff - rp)}
        if r_i is not None and r_c is not None and abs(r_i - r_c) > 0.005:
            rp = fe.r2((r_i - r_c) * frac)
            return {"category": "wrong_rate", "text": f"Wrong rate ({_fmt(rp)})", "utilisation_part": None,
                    "rate_part": rp, "residual": fe.r2(diff - rp)}
        return {"category": "unknown", "text": "Unknown", "utilisation_part": None, "rate_part": None,
                "residual": diff}
    up = fe.r2((q_i - q_c) * r_c) if q_i is not None and q_c is not None and r_c is not None else None
    q_r = q_i if q_i is not None else q_c
    rp = fe.r2((r_i - r_c) * q_r) if r_i is not None and r_c is not None and q_r is not None else None
    residual = fe.r2(diff - (up or 0.0) - (rp or 0.0))
    util = q_i is not None and q_c is not None and abs(q_i - q_c) > max(1.0, 0.005 * abs(q_c))
    rate_cat = None
    if r_i is not None and r_c is not None:
        r_prev = control.prev_rate(month, label)
        if r_prev is not None and abs(r_i - r_prev) <= 0.005 and abs(r_i - r_c) > 0.005:
            rate_cat = "escalation_not_applied"
        elif abs(r_i - r_c) > 0.005:
            rate_cat = "wrong_rate"
    rate_txt = {"escalation_not_applied": lambda c: f"{c} (rate {_fmt(rp)})",
                "wrong_rate": lambda c: f"{c} ({_fmt(rp)})"}
    names = {"escalation_not_applied": "Escalation not applied", "wrong_rate": "Wrong rate"}
    base = {"utilisation_part": up, "rate_part": rp, "residual": residual}
    if util and rate_cat:
        u_txt = f"utilisation differs ({_fmt(up)})"
        tail = f"; residual {_fmt(residual, False)}"
        if abs(rp or 0.0) >= abs(up or 0.0):
            text = rate_txt[rate_cat](names[rate_cat]) + "; " + u_txt + tail
            cat = rate_cat
        else:
            text = u_txt[0].upper() + u_txt[1:] + "; " + rate_txt[rate_cat](names[rate_cat].lower()) + tail
            cat = "utilisation_differs"
        return {"category": cat, "text": text, **base}
    if util:
        return {"category": "utilisation_differs", "text": f"Utilisation differs ({_fmt(up)})", **base}
    if rate_cat:
        return {"category": rate_cat, "text": rate_txt[rate_cat](names[rate_cat]), **base}
    return {"category": "unknown", "text": "Unknown", **base}


def _claim_est(control: Control, month, label: str) -> dict | None:
    e = control.claims.get((_ymd(_ms(month)), label))
    if e is None:
        return None
    return {"estimate": e["estimate"], "source": e["source"], "quantity": None, "quantity_unit": None, "rate": None,
            "reduction": 0.0, "visits": e["visits"]}


# ───────────────────────── claim guard (SCHEMA §B5.12 checks on a claim invoice) ─────────────────────────
_LIMIT_WORDS = {  # claim_check binding name → (short, words in the message, why category)
    "reserve balance": ("balance", "reserve balance", "over_balance"),
    "cap left for this shop visit": ("cap", "cap left for this shop visit", "over_cap"),
    "invoice less lessor contribution": ("cost less lessor share", "shop cost less the lessor's share",
                                         "over_lessor_share"),
    "invoice": ("cost", "shop cost", "over_cost"),
}


def claim_guard(control: Control, month, label: str, amount, currency=None) -> dict | None:
    """The claim check (financial/claim_check.py) of a claim invoice of ``amount`` on the computed claim
    of (claim month, rate): limits = the reserve balance the claim draws on (lease setting
    claim_balance_at), the cap left, the shop cost less the lessor's share. None when the cell has no
    computed claim. Adds ``over`` = [{limit, value, excess, text}] for every limit exceeded, ``why``
    (one line) and ``message`` (for the approval)."""
    from fleet_erp.financial.claim_check import check_claim
    key = (_ymd(_ms(month)), label)
    b = control.claim_basis.get(key)
    est = control.claims.get(key)
    if not control.ok or b is None or est is None:
        return None
    col = control.column(label) or {}
    lev = control._lev(col.get("event_id"), col.get("unit_id")) if col else None
    visits = [control.visits.get(v) or {} for v in est["visits"]]
    lc = b.get("lessor_contribution")
    out = check_claim(
        lease={"Currency": col.get("currency") or control.lease["currency"],
               "Delivery_Date": control.lease["delivery"], "Redelivery_Date": control.lease["redelivery"]},
        rate={"Reimbursable": "Yes" if (lev or {}).get("reimbursable", True) else "No",
              "Reimbursement_Cap": (lev or {}).get("cap"), "Params": {}},
        date=b.get("claim_date") or _ymd(_ms(month)), amount=amount, currency=currency,
        invoice=b.get("cost"), contribution=lc if lc else None, balance=b.get("balance"),
        visits=[{"start": v.get("start"), "back": v.get("return")} for v in visits if v.get("start")])
    amt = _num(amount)
    over = []
    if amt is not None:
        for lim in out["limits"]:
            if amt > lim["value"] + 0.005:
                short, words, cat = _LIMIT_WORDS.get(lim["name"], (lim["name"], lim["name"], "over_limit"))
                over.append({"limit": lim["name"], "value": lim["value"], "excess": fe.r2(amt - lim["value"]),
                             "category": cat, "text": f"Over {short} (+{_fmt(amt - lim['value'], False)})"})
    over.sort(key=lambda x: x["value"])
    out.update({"claim_balance_at": b.get("balance_at"), "balance_return": b.get("balance_return"),
                "balance_induction": b.get("balance_induction"), "cost": b.get("cost"),
                "lessor_contribution": lc, "cap": (lev or {}).get("cap"), "over": over,
                "over_limit": bool(over), "why": "; ".join([over[0]["text"]] + [x["text"][0].lower() + x["text"][1:]
                                                                              for x in over[1:]]) if over else None,
                "message": None})
    if over:
        o = over[0]
        words = _LIMIT_WORDS.get(o["limit"], (o["limit"], o["limit"], ""))[1]
        out["message"] = (f"Claim {_fmt(amt, False)} is over the {words} {_fmt(o['value'], False)} — approve the "
                          "balance only, or approve anyway with a reason.")
    return out


def _claim_why(control: Control, month, label: str, invoiced: float, estimate: float, guard: dict | None) -> dict:
    diff = fe.r2(invoiced - estimate)
    base = {"utilisation_part": None, "rate_part": None, "residual": diff}
    if guard and guard["over"]:
        return {**base, "category": guard["over"][0]["category"], "text": guard["why"]}
    if guard:
        other = guard["balance_induction"] if guard.get("claim_balance_at") != "induction" else guard["balance_return"]
        if other is not None:
            alt = other
            b = control.claim_basis.get((_ymd(_ms(month)), label)) or {}
            if b.get("lesser_of_cost") and b.get("cost_left") is not None:
                alt = min(alt, max(b["cost_left"], 0.0))
            if b.get("cap") is not None:
                alt = min(alt, b["cap"])
            alt = fe.r2(max(alt, 0.0))
            if abs(alt - estimate) >= 0.005 and not fe.flag_difference(invoiced, alt):
                bd = fe.r2(alt - estimate)
                return {**base, "category": "balance_date_differs", "text": f"Balance date differs ({_fmt(bd)})",
                        "rate_part": None, "residual": fe.r2(diff - bd)}
    return {**base, "category": "unknown", "text": "Unknown"}


# ───────────────────────── checks before approval (currency, plausibility, claim guard) ─────────────────────────
_OTHER_RX = re.compile(r"\b(interest|late\s+(payment|fee|charge)s?|penalt(y|ies)|bank\s+(charge|fee)s?|"
                       r"admin(istration|istrative)?\s+(fee|charge)s?|handling\s+(fee|charge)s?|legal\s+(fee|cost)s?|"
                       r"vat|sales\s+tax|withholding\s+tax|default\s+interest)\b", re.I)


def is_other_charge(text) -> bool:
    """Interest, late fees, penalties, bank / admin / legal charges, taxes: never rent or reserves."""
    return bool(_OTHER_RX.search(_s(text)))


def line_currency(ln: dict, docs: dict | None = None) -> str | None:
    c = _s(ln.get("Currency")) or _s(((docs or {}).get(_s(ln.get("Doc_ID"))) or {}).get("currency"))
    return c.upper() if c else None


def _confirmed(ln: dict) -> set[str]:
    return {x.strip() for x in _s(ln.get("Confirmed")).split(",") if x.strip()}


def line_checks(control: Control, ln: dict, all_lines: list[dict] | None = None, docs: dict | None = None) -> list[dict]:
    """Checks an assigned line must pass before it is approved: [{id, severity, needs, text, confirmed}].
    severity "blocking" → never approved; needs "confirm" → approve with confirm = true (currency differs,
    amount implausible for the rate, quantity unit not the rate's basis, visit outside the lease); needs
    "approve_over_limit" → decision approve_over_limit with a reason (claim over the most claimable, or
    on a reserve that is not reimbursable)."""
    if control is None or not control.ok or not inv.is_assigned(ln):
        return []
    k = cell_key(ln, control)
    if k is None:
        return []
    cat, m, lab = k
    col = control.column(lab) or {}
    ccy = _s(col.get("currency") or control.lease["currency"]).upper()
    lc = line_currency(ln, docs)
    out = []
    if lc and ccy and lc != ccy:
        if cat == "claims":
            out.append({"id": "currency_differs", "severity": "blocking", "needs": None,
                        "text": f"Currency differs: invoice in {lc}, lease in {ccy} — a claim is never approved "
                                "in another currency."})
        else:
            out.append({"id": "currency_differs", "severity": "warning", "needs": "confirm",
                        "text": f"Currency differs: invoice in {lc}, lease in {ccy} — no difference worked out; "
                                "approve only with an explicit confirmation."})
    amt = _num(ln.get("Amount"))
    me = (_s(ln.get("Doc_ID")), inv.line_no(ln))
    same_cell = [x for x in (all_lines if all_lines is not None else [ln]) if cell_key(x, control) == k
                 and (_s(x.get("Doc_ID")), inv.line_no(x)) != me] + [ln]
    if cat in ("rent", "maintenance"):
        est = control.estimate(m, lab) or {}
        e = est.get("estimate")
        # the month's total as it would count (a credit note or a supplement nets with its invoice)
        cell = _cell(control, m, lab, same_cell, docs or {}, cat)
        mine = next((x for x in cell.get("lines") or [] if (x["doc_id"] or "", x["line_no"] or "") == me), None)
        tot = cell.get("invoiced") if mine is None or mine["counted"] else \
            fe.r2((cell.get("invoiced") or 0.0) + (amt or 0.0))        # as if counted too (approve as additional)
        if tot is not None and e is not None and abs(e) >= 0.005 and abs(tot) >= 0.005:
            ratio = abs(tot) / abs(e)
            if ratio < 0.1 or ratio > 10:
                out.append({"id": "implausible_amount", "severity": "warning", "needs": "confirm",
                            "text": f"Line is {_fmt(abs(amt or 0.0), False)} against an estimate of "
                                    f"{_fmt(abs(e), False)} for {lab} — check the rate it is assigned to."})
        unit = _s(ln.get("Quantity_Unit"))
        bases = text_bases(unit) if unit else set()
        basis = col.get("basis")
        if bases and basis and basis not in bases:
            out.append({"id": "unit_mismatch", "severity": "warning", "needs": "confirm",
                        "text": f"Quantity unit {unit} does not fit {lab} (billed per {basis})."})
    elif cat == "claims":
        cell = _cell(control, m, lab, same_cell, docs or {}, "claims")
        g = cell.get("claim_check")
        if g:
            if g["over_limit"]:
                out.append({"id": "claim_over_limit", "severity": "warning", "needs": "approve_over_limit",
                            "text": g["message"], "why": g["why"]})
            ids = {w["id"] for w in g["warnings"]}
            if "C4" in ids:
                out.append({"id": "claim_not_reimbursable", "severity": "warning", "needs": "approve_over_limit",
                            "text": "This reserve is not reimbursable under the lease — approve only with a reason."})
            if "C6" in ids:
                out.append({"id": "visit_outside_lease", "severity": "warning", "needs": "confirm",
                            "text": "The shop visit started outside the lease."})
    ok = _confirmed(ln)
    for x in out:
        x["confirmed"] = x["id"] in ok
    return out


def open_checks(checks: list[dict], decision: str, confirm: bool) -> list[dict]:
    """The checks still stopping an approval with this decision / confirmation."""
    left = []
    for x in checks:
        if x["severity"] == "blocking":
            left.append(x)
        elif x.get("confirmed"):
            continue
        elif x["needs"] == "approve_over_limit" and decision != "approve_over_limit":
            left.append(x)
        elif x["needs"] == "confirm" and not (confirm or decision == "approve_over_limit"):
            left.append(x)
    return left


def _visit_view(control: Control, vid: str) -> dict | None:
    v = control.visits.get(vid)
    if not v:
        return None
    return {k: v.get(k) for k in ("visit_id", "unit_id", "serial", "event_ids", "start", "return", "claim_month",
                                  "cost", "claim", "own_share", "source")}


def roles(lines: list[dict], docs: dict | None = None) -> dict[int, tuple[str, str | None]]:
    """Role of each line of one cell (plan §8), lines in the order they arrived: {index: (role, why)}.
    credit_note / debit_note → net against the original (counted); the first invoice → original; a
    later invoice that refers to it (replaces it) → replacement and the earlier → replaced; a later
    same-sign invoice → possible_duplicate (not counted) until approved as additional (→ additional)
    or rejected; rejected lines → rejected (an earlier rejected invoice lets the next one count)."""
    out: dict[int, tuple[str, str | None]] = {}
    order = sorted(range(len(lines)), key=lambda i: (_s((docs or {}).get(_s(lines[i].get("Doc_ID")), {})
                                                         .get("uploaded_at")), i))
    if order != list(range(len(lines))):
        res = roles([lines[i] for i in order], docs)
        return {order[j]: r for j, r in res.items()}
    counted_docs: list[str] = []                     # doc ids whose invoice lines count
    doc_role: dict[str, tuple[str, str | None]] = {}
    inv_no = {}
    for i, x in enumerate(lines):
        did = _s(x.get("Doc_ID"))
        inv_no.setdefault(did, _s(x.get("Invoice_No")) or _s((docs or {}).get(did, {}).get("invoice_no")))
        if inv.line_state(x) == "rejected":
            out[i] = ("rejected", None)
            continue
        dt = doc_type_of(x)
        if dt != "invoice":
            out[i] = (dt, None)
            continue
        if did in doc_role:
            out[i] = doc_role[did]
            continue
        amt = _num(x.get("Amount")) or 0.0
        prev = [d for d in counted_docs if d != did]
        prev_sum = sum(_num(y.get("Amount")) or 0.0 for j, y in enumerate(lines)
                       if _s(y.get("Doc_ID")) in prev and out.get(j, ("",))[0] in ("original", "replacement",
                                                                                   "additional"))
        ref = _s(x.get("Refers_To"))
        if not prev:
            r = ("original", None)
        elif ref and any(inv_no.get(d) == ref for d in prev):
            r = ("replacement", f"replaces {ref}")
            for d in [d for d in prev if inv_no.get(d) == ref]:
                counted_docs.remove(d)
                doc_role[d] = ("replaced", f"replaced by {inv_no.get(did) or did}")
                for j, y in enumerate(lines):
                    if _s(y.get("Doc_ID")) == d and out.get(j, ("",))[0] in ("original", "replacement", "additional"):
                        out[j] = doc_role[d]
        elif inv._yes(x.get("Additional")) or (amt * prev_sum < 0):
            r = ("additional", None)
        else:
            same_no = [d for d in prev if inv_no.get(d) and inv_no.get(d) == inv_no.get(did)]
            same_amt = [d for d in prev if any(abs((_num(y.get("Amount")) or 0.0) - amt) < 0.005
                                               for y in lines if _s(y.get("Doc_ID")) == d)]
            why = ("same invoice number" if same_no else "same amount" if same_amt else "same period and lessor")
            r = ("possible_duplicate", f"{why} as {inv_no.get(prev[0]) or prev[0]}")
        doc_role[did] = r
        out[i] = r
        if r[0] in ("original", "replacement", "additional"):
            counted_docs.append(did)
    return out


_COUNTED = ("original", "replacement", "additional", "credit_note", "debit_note")


def _cell(control: Control, month, label: str, lines: list[dict], docs: dict, category: str = "maintenance") -> dict:
    claims = category == "claims"
    est = _claim_est(control, month, label) if claims else control.estimate(month, label)
    rl = roles(lines, docs)
    active = [x for i, x in enumerate(lines) if rl[i][0] in _COUNTED]
    dup = [x for i, x in enumerate(lines) if rl[i][0] == "possible_duplicate"]
    used = active or [x for i, x in enumerate(lines) if rl[i][0] == "rejected"] or lines
    out = {"estimate": est["estimate"] if est else None, "estimate_source": est["source"] if est else None,
           "quantity": est["quantity"] if est else None, "quantity_unit": est["quantity_unit"] if est else None,
           "rate": est["rate"] if est else None, "invoiced": None, "difference": None, "difference_pct": None,
           "flagged": False, "status": "none", "explanation": None, "doc_ids": [], "lines": [],
           "possible_duplicate": False}
    if est and est.get("no_utilisation_estimate"):          # only on a month estimated without utilisation entered
        out["no_utilisation_estimate"] = True
    if claims:
        out["visit"] = _visit_view(control, est["visits"][0]) if est and est["visits"] else None
    if not lines:
        due = est is not None and abs(est["estimate"] or 0.0) >= 0.005 and control.closed(month) \
            and (control.control_from is None or _ms(month) >= control.control_from)
        out["status"] = "awaiting_invoice" if due else "none"
        return out
    col = control.column(label) or {}
    ccy = _s(col.get("currency") or (control.lease or {}).get("currency")).upper()
    odd = [x for x in used if line_currency(x, docs) not in (None, ccy)] if ccy else []
    same = [x for x in used if x not in odd]
    total = fe.r2(sum(_num(x.get("Amount")) or 0.0 for x in same))
    invoiced = fe.r2(abs(total)) if claims else total
    estimate = out["estimate"] if out["estimate"] is not None else 0.0
    diff = fe.r2(invoiced - estimate)
    flagged = fe.flag_difference(invoiced, estimate)
    if odd:                                   # never summed with the lease currency, never "difference 0"
        flagged = True
    ust = [inv.line_state(x) for x in used]
    if "pending" in ust or dup:
        status = "to_review"
    elif not active:
        status = "rejected"
    else:
        status = "approved_with_difference" if flagged else "approved"
    guard = claim_guard(control, month, label, invoiced) if claims and same else None
    if odd:
        cur = sorted({line_currency(x, docs) for x in odd})
        why = {"category": "currency_differs", "text": f"Currency differs: invoice in {', '.join(cur)}, lease in {ccy}",
               "utilisation_part": None, "rate_part": None, "residual": None}
    elif not flagged:
        why = None
    elif claims:
        why = _claim_why(control, month, label, invoiced, estimate, guard)
    else:
        why = explain(control, month, label, est, used, invoiced)
    if claims:
        out["claim_check"] = guard
    if odd:
        by_ccy: dict[str, float] = {}
        for x in odd:
            c = line_currency(x, docs)
            by_ccy[c] = fe.r2(by_ccy.get(c, 0.0) + (_num(x.get("Amount")) or 0.0))
        out["currency_differs"] = True
        out["invoiced_other_currency"] = [{"currency": c, "amount": fe.r2(abs(a)) if claims else a}
                                          for c, a in sorted(by_ccy.items())]
        if not same:
            invoiced = None
        diff = None
    out.update({"invoiced": invoiced, "difference": diff,
                "difference_pct": fe.r2(diff / abs(estimate) * 100) if diff is not None and abs(estimate) >= 0.005
                else None,
                "flagged": flagged, "status": status, "explanation": why,
                "doc_ids": list(dict.fromkeys(_s(x.get("Doc_ID")) for x in lines)),
                "lines": [{**line_ref(x, docs), "doc_type": doc_type_of(x), "role": rl[i][0],
                           "counted": rl[i][0] in _COUNTED, "why": rl[i][1]} for i, x in enumerate(lines)],
                "possible_duplicate": bool(dup), "parts": _parts(lines, rl, claims)})
    return out


def _parts(lines: list[dict], rl: dict, claims: bool) -> dict:
    """What makes up Invoiced (plan §8): invoices + debit notes + credit notes (signed as shown in the
    cell: for a claim, money back is positive), and the amount not counted (possible duplicates)."""
    sg = -1.0 if claims else 1.0
    def tot(pred):
        return fe.r2(sg * sum(_num(x.get("Amount")) or 0.0 for i, x in enumerate(lines) if pred(rl[i][0])))
    return {"invoices": tot(lambda r: r in ("original", "replacement", "additional")),
            "debit_notes": tot(lambda r: r == "debit_note"), "credit_notes": tot(lambda r: r == "credit_note"),
            "not_counted": tot(lambda r: r == "possible_duplicate")}


def line_ref(ln: dict, docs: dict | None = None) -> dict:
    d = (docs or {}).get(_s(ln.get("Doc_ID"))) or {}
    return {"doc_id": _s(ln.get("Doc_ID")) or None,
            "invoice_no": _s(ln.get("Invoice_No")) or d.get("invoice_no") or None,
            "line_no": inv.line_no(ln) or None, "status": inv.line_state(ln), "amount": _num(ln.get("Amount"))}


def line_view(ln: dict, docs: dict | None = None) -> dict:
    """An invoice line as the tab shows it."""
    m = line_month(ln)
    match = ln.get("match") or {}
    return {**line_ref(ln, docs), "description": _s(ln.get("Description")) or _s(ln.get("Notes")) or None,
            "line_type": _s(ln.get("Line_Type")) or "Other", "month": _ymd(m),
            "quantity": _num(ln.get("Quantity")), "quantity_unit": _s(ln.get("Quantity_Unit")) or None,
            "rate": _num(ln.get("Rate")), "currency": _s(ln.get("Currency")) or None,
            "rate_label": _s(ln.get("Rate_Label")) or None, "event_id": _s(ln.get("Event_ID")) or None,
            "unit_id": _s(ln.get("Unit_ID")) or None, "assigned": inv.is_assigned(ln),
            "confidence": _num(ln.get("Allocation_Confidence")), "match_note": match.get("note"),
            "notes": _s(ln.get("Notes")) or None}


def _mine(control: Control, lines: list[dict], docs: dict) -> list[dict]:
    return [ln for ln in lines if _s(ln.get("Lease_ID")) == control.lease_id
            or (not _s(ln.get("Lease_ID"))
                and _s((docs.get(_s(ln.get("Doc_ID"))) or {}).get("lease_id")) == control.lease_id)]


def config_value(ds, name: str):
    for r in _sheet(ds, "Config") if ds is not None else []:
        if _s(r.get("Setting")).lower() == name.lower():
            return r.get("Value")
    return None


def as_of_month(ds) -> pd.Timestamp:
    d = pd.to_datetime(config_value(ds, "As_Of_Date"), errors="coerce")
    t = pd.Timestamp.now() if pd.isna(d) else pd.Timestamp(d)
    return pd.Timestamp(t.year, t.month, 1)


def control_from(ds, lines: list[dict] | None, status_month=None) -> pd.Timestamp:
    """Where invoice control starts (P2-5): Config ``Control_From`` (YYYY-MM), else the first month an
    uploaded invoice covers, else the status month − 3. Earlier months are never "awaiting invoice" or
    "not received"."""
    v = config_value(ds, "Control_From")
    if _s(v):
        try:
            m = parse_month(v if not isinstance(v, (pd.Timestamp,)) else v)
            if m is not None:
                return m
        except ValueError:
            pass
    ms = [line_month(x) for x in lines or []]
    ms = [m for m in ms if m is not None]
    if ms:
        return min(ms)
    s = _ms(status_month) if status_month is not None else as_of_month(ds)
    return s - pd.offsets.MonthBegin(3)


def grid(control: Control, category: str, lines: list[dict], docs: dict | None = None,
         frm=None, to=None) -> dict:
    """GET /db/invoice-control/{lease_id}: months × columns (§9.1) with the board status per cell.
    category rent | maintenance | claims (claims: rows = claim months of the visits, estimate = the
    computed claim of that visit)."""
    category = (category or "maintenance").lower()
    if category not in CATEGORIES:
        raise ValueError("category must be rent, maintenance or claims")
    docs = docs or {}
    out = {"lease_id": control.lease_id, "category": category, "idle": not control.ok,
           "asset_id": control.lease["asset_id"] if control.lease else None,
           "currency": control.lease["currency"] if control.lease else None,
           "status_month": _ymd(control.status_month), "control_from": None, "threshold": "max(0.5 %, 1.00)",
           "columns": [], "rows": [], "other_lines": [], "documents": [], "issues": control.issues}
    if not control.ok:
        return out
    control.control_from = control_from(control.ds, lines, control.status_month)
    if control.lease.get("record_from") is not None:        # nothing is checked before Record_From
        control.control_from = max(control.control_from, _ms(control.lease["record_start"]))
    out["control_from"] = _ymd(control.control_from)
    mine = _mine(control, lines, docs)
    by_cell: dict[tuple, list] = {}
    other = []
    for ln in mine:
        k = cell_key(ln, control)
        if k is None:
            if tab_of(ln) == category:
                why = _other_reason(ln)
                if why == "claim":
                    why = "no_visit"
                other.append({**line_view(ln, docs), "reason": why})
            continue
        by_cell.setdefault(k, []).append(ln)
    keys = [k for k in by_cell if k[0] == category]
    last = max((pd.Timestamp(k[1]) for k in keys), default=None)
    if category == "rent":
        cols = [control.rent_column()] if control.rent else []
        months = control.months(last)
    elif category == "maintenance":
        cols = control.columns
        months = control.months(last)
    else:
        labs = {lab for (_m, lab) in control.claims} | {k[2] for k in keys}
        cols = [c for c in control.columns if c["rate_label"] in labs]
        end = control.status_month if last is None or last < control.status_month else last
        months = sorted({pd.Timestamp(m) for (m, _l) in control.claims if pd.Timestamp(m) <= end}
                        | {pd.Timestamp(k[1]) for k in keys})
    labels = [c["rate_label"] for c in cols]
    a, b = _ms(frm), _ms(to)
    rows = []
    for m in months:
        if (a is not None and m < a) or (b is not None and m > b):
            continue
        key = _ymd(m)
        cells = {lab: _cell(control, key, lab, by_cell.get((category, key, lab), []), docs, category) for lab in labels}
        row = {"month": key, "cells": cells, "before_control": m < control.control_from}
        if category != "rent":
            tot: dict[str, dict] = {}
            for c in cols:
                x = cells[c["rate_label"]]
                t = tot.setdefault(c["currency"] or "", {"currency": c["currency"], "estimate": 0.0,
                                                          "invoiced": None, "difference": None, "_inv_est": 0.0})
                t["estimate"] = fe.r2(t["estimate"] + (x["estimate"] or 0.0))
                if x["invoiced"] is not None:
                    t["invoiced"] = fe.r2((t["invoiced"] or 0.0) + x["invoiced"])
                    t["_inv_est"] = fe.r2(t["_inv_est"] + (x["estimate"] or 0.0))
            for t in tot.values():
                if t["invoiced"] is not None:
                    t["difference"] = fe.r2(t["invoiced"] - t["_inv_est"])
                del t["_inv_est"]
            row["totals"] = list(tot.values())
        rows.append(row)
    out["columns"] = cols
    out["rows"] = rows
    out["other_lines"] = other
    used_docs = list(dict.fromkeys(_s(ln.get("Doc_ID")) for ln in mine if _s(ln.get("Doc_ID"))))
    out["documents"] = [doc_view(docs.get(d) or {"doc_id": d}) for d in used_docs]
    return out


def doc_view(d: dict) -> dict:
    return {"doc_id": d.get("doc_id"), "invoice_no": d.get("invoice_no"), "status": d.get("status"),
            "board_status": BOARD_DOC_STATUS.get(d.get("status") or "", d.get("status")),
            "file_name": d.get("file_name"), "month": _ymd(_month_of_doc(d))}


BOARD_DOC_STATUS = {"pending_approval": "to_review", "read": "to_review", "uploaded": "to_review"}


def _month_of_doc(d: dict):
    y, m = _num(d.get("year")), _num(d.get("month"))
    return pd.Timestamp(int(y), int(m), 1) if y is not None and m is not None else None


def line_flags(control: Control, lines: list[dict]) -> dict[tuple, bool]:
    """{(doc_id, line_no): flagged} — a line is flagged when its grid cell is (§9.3)."""
    by_cell: dict[tuple, list] = {}
    for ln in lines:
        k = cell_key(ln, control)
        if k is not None:
            by_cell.setdefault(k, []).append(ln)
    out = {}
    for (cat, m, lab), lns in by_cell.items():
        c = _cell(control, m, lab, lns, {}, cat)
        for ln in lns:
            out[(_s(ln.get("Doc_ID")), inv.line_no(ln))] = bool(c["flagged"])
    return out


def line_roles(control: Control, lines: list[dict], docs: dict | None = None) -> dict[tuple, dict]:
    """{(doc_id, line_no): {role, why, cell, replaced: [(doc_id, line_no, invoice_no)]}} for every line
    in a cell (plan §8)."""
    by_cell: dict[tuple, list] = {}
    for ln in lines:
        k = cell_key(ln, control)
        if k is not None:
            by_cell.setdefault(k, []).append(ln)
    out = {}
    for k, lns in by_cell.items():
        rl = roles(lns, docs)
        for i, ln in enumerate(lns):
            r, why = rl[i]
            rep_ = []
            if r == "replacement":
                rep_ = [(_s(y.get("Doc_ID")), inv.line_no(y)) for j, y in enumerate(lns) if rl[j][0] == "replaced"]
            out[(_s(ln.get("Doc_ID")), inv.line_no(ln))] = {"role": r, "why": why, "cell": k, "replaced": rep_}
    return out


def cells_for(control: Control, lines: list[dict], all_lines: list[dict], docs: dict | None = None) -> list[dict]:
    """The grid cells ``lines`` land in (after an upload / assign / decision)."""
    if control.ok:
        control.control_from = control_from(control.ds, all_lines, control.status_month)
    want = []
    for ln in lines:
        k = cell_key(ln, control)
        if k is not None and k not in want:
            want.append(k)
    out = []
    for cat, m, lab in want:
        lns = [x for x in all_lines if cell_key(x, control) == (cat, m, lab)]
        out.append({"category": cat, "month": m, "rate_label": lab, **_cell(control, m, lab, lns, docs or {}, cat)})
    return out


# ───────────────────────── upload without a lease (plan §5.1) ─────────────────────────

def _sheet(ds, name) -> list[dict]:
    try:
        df = ds.get(name)
    except Exception:
        df = None
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return []
    return df.to_dict("records")


def global_candidates(ds, month=None) -> list[dict]:
    """Rates of every lease (in force in ``month`` when given), for the model when the lease is not
    known yet: [{lease_id, asset_id, lessor, rate_label, event_id, unit_id, serial, position, basis}].
    Light (no engine run); the rate is re-checked against the lease's own estimates once resolved."""
    if ds is None:
        return []
    from fleet_erp.financial.loader import load as load_model
    try:
        fm = load_model(ds)
    except Exception:
        return []
    fleet = {}
    for r in _sheet(ds, "Fleet"):
        t = _s(r.get("Tail"))
        if t:
            fleet[t] = {"msn": _s(r.get("MSN")), "LH": _s(r.get("LHENG_ESN")), "RH": _s(r.get("RHENG_ESN")),
                        "APU": _s(r.get("APU_SN"))}
    pos = {u: p for f in fleet.values() for p in ("LH", "RH", "APU") for u in [f[p]] if u}
    kinds = {_s(r.get("Component_ID") or r.get("Unit_ID")): _s(r.get("Unit_Kind")).upper()
             for r in _sheet(ds, "Components")}
    ev_kind = {}
    for r in _sheet(ds, "Events"):
        ev_kind.setdefault(_s(r.get("Event_ID")).upper(), _s(r.get("Unit_Kind")).upper())
    m = _ms(month)
    out = []
    for l in fm.leases:
        if l["owned"] or (m is not None and not (l["delivery"] <= m + pd.offsets.MonthEnd(0)
                                                 and l["redelivery"] >= m)):
            continue
        a = l["asset_id"]
        base = {"lease_id": l["lease_id"], "asset_id": a, "lessor": l["lessor"] or None}
        f = fleet.get(a, {})
        if l["monthly_rent"] or any(p.get("rent") for p in fm.periods.get(l["lease_id"], [])):
            out.append({**base, "rate_label": RENT, "event_id": None, "unit_id": a, "serial": f.get("msn") or a,
                        "position": None, "basis": "MONTH"})
        seen = set()
        for v in fm.lease_events:
            if v["lease_id"] != l["lease_id"] or not fe.is_mr_rate(v):
                continue
            if m is not None:                    # in force that month: charged and paid as MR on one of its days
                w = fe.mr_window(v)
                me = m + pd.offsets.MonthEnd(0)
                if (w[0] is not None and w[0] > me) or (w[1] is not None and w[1] < m) \
                        or not fe.rate_in_force(v, m, me):
                    continue
            e = v["event_id"]
            if v["unit_id"]:
                units = [v["unit_id"]]
            elif l["asset_kind"] != "AIRCRAFT" or fe.covers(v):
                units = [a]
            else:
                k = ev_kind.get(e.upper(), "")
                own = {w["unit_id"] for w in fm.lease_events if w["lease_id"] == l["lease_id"] and w["event_id"] == e
                       and w["unit_id"]}
                units = [u for u in ([u for u in (f.get("LH"), f.get("RH")) if u] if k == "ENGINE" else
                                     [f["APU"]] if k == "APU" and f.get("APU") else []) if u not in own] or [a]
            others = any(w["unit_id"] for w in fm.lease_events if w["lease_id"] == l["lease_id"] and w["event_id"] == e)
            for u in units:
                if (e, u) in seen:
                    continue
                seen.add((e, u))
                k = kinds.get(u) or ("ENGINE" if pos.get(u) in ("LH", "RH") else "APU" if pos.get(u) == "APU" else "")
                # the label rule of financial/labels.py (same as Cash Flows and Rates)
                if u == a and l["asset_kind"] == "AIRCRAFT":
                    lab, k = e, "AIRFRAME"
                elif v["unit_id"] or l["asset_kind"] != "AIRCRAFT":
                    lab = rate_label(e, u, pos)
                else:
                    lab = rate_label(e, None, pos, covered=[u], others=others)
                out.append({**base, "rate_label": lab, "event_id": e, "unit_id": u,
                            "serial": f.get("msn") if k == "AIRFRAME" else u, "position": pos.get(u),
                            "basis": fe._QTY_UNIT.get(v["basis"], v["basis"])})
    return out


_GENERIC = {"lessor", "lessors", "leasing", "lease", "ltd", "limited", "inc", "llc", "plc", "company", "aviation",
            "aircraft", "capital", "finance", "financial", "holdings", "group", "the", "and", "engine", "engines",
            "designated", "activity", "dac", "gmbh", "sarl", "corp", "corporation", "trust"}


def lessor_match(a: str, b: str) -> bool:
    """Same lessor: a distinctive word in common (generic company words ignored), or one name inside
    the other."""
    a, b = _s(a).lower(), _s(b).lower()
    if not a or not b:
        return False
    ta = {t for t in re.findall(r"[a-z0-9]+", a) if len(t) > 2} - _GENERIC
    tb = {t for t in re.findall(r"[a-z0-9]+", b) if len(t) > 2} - _GENERIC
    return bool(ta & tb) or a in b or b in a


def _lease_label(l: dict) -> str:
    span = f"{pd.Timestamp(l['delivery']):%Y-%m}–{pd.Timestamp(l['redelivery']):%Y-%m}"
    who = f"{l['lessor']}, " if l.get("lessor") else ""
    return f"{l['lease_id']} · {l['asset_id']} ({who}{span})"


_REF_PREFIX = re.compile(r"^\s*(?:APU\s*S/?N|ENGINE\s*S/?N|E?SN|MSN|S/N|SER(?:IAL)?\.?(?:\s*(?:NO|NR|NUMBER)\.?)?|"
                         r"TAIL(?:\s*NO\.?)?|REG(?:ISTRATION)?\.?(?:\s*(?:NO|MARK)\.?)?|A/C|AIRCRAFT|ENGINE|APU)"
                         r"\s*[:#.\-]?\s*", re.I)


def asset_ref_keys(ref) -> list[str]:
    """Normalised keys an asset reference may denote: "MSN 9911" → 9911, "ESN QE202" → QE202, "S/N QA801"
    → QA801, "Tail SX-ABC" / "Reg. SX-ABC" → SXABC; also the reference as printed and each token in it."""
    t = _s(ref)
    if not t:
        return []
    out = [inv._norm(t)]
    for part in re.split(r"[;,/|]\s+|\s+/\s+|\s+-\s+|\s{2,}", t):
        p = part
        for _ in range(3):
            q = _REF_PREFIX.sub("", p, count=1)
            if q == p:
                break
            p = q
        out.append(inv._norm(p))
        out += [inv._norm(tok) for tok in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]*", p) if len(inv._norm(tok)) >= 3]
    return [k for k in dict.fromkeys(out) if k]


def resolve_lease(ds, detected: dict, lines: list[dict], month=None, lease_hint: str | None = None,
                  known: dict | None = None) -> dict:
    """The lease of an uploaded invoice, deterministically from the asset it names (tail / MSN / ESN /
    APU S/N via Leases, Fleet, Components) and its month(s) (lease in force), narrowed by the lessor:
    {lease_id | None, candidates: [{lease_id, asset, label}], reason}. A lease on the asset itself
    wins over one on the aircraft the unit is installed on; two or more left → the user picks."""
    from fleet_erp.financial.loader import load as load_model
    try:
        fm = load_model(ds) if ds is not None else None
    except Exception:
        fm = None
    leases = {l["lease_id"]: l for l in (fm.leases if fm else []) if not l["owned"]}
    view = lambda ids: [{"lease_id": i, "asset": leases[i]["asset_id"], "label": _lease_label(leases[i])}  # noqa: E731
                        for i in ids]
    if lease_hint:
        if lease_hint in leases:
            return {"lease_id": lease_hint, "candidates": view([lease_hint]), "reason": "lease given"}
        return {"lease_id": None, "candidates": view(sorted(leases)), "reason": f"lease {lease_hint} not found"}
    if not leases:
        return {"lease_id": None, "candidates": [], "reason": "no leases"}
    months = {line_month(ln) for ln in lines} - {None}
    if _ms(month) is not None:
        months.add(_ms(month))

    def in_period(l):
        return not months or any(l["delivery"] <= mm + pd.offsets.MonthEnd(0) and l["redelivery"] >= mm
                                 for mm in months)
    wb = dict(getattr(ds, "sheets", {}) or {})
    ref_index, on_tail = inv._assets(wb)
    # a credit / debit note (or replacement) naming a known invoice: that invoice's lease (P1-5)
    ref_no = _s(detected.get("refers_to_invoice_no"))
    hit = (known or {}).get(ref_no.lower()) if ref_no else None
    if hit and hit.get("lease_id") in leases:
        return {"lease_id": hit["lease_id"], "candidates": view([hit["lease_id"]]),
                "reason": f"refers to invoice {ref_no}", "month": hit.get("month")}
    explicit = [detected.get("asset_ref")] + [ln.get(c) for ln in lines for c in ("Asset_Ref", "Unit_ID")]
    assets = set()
    for r in explicit:
        for k in asset_ref_keys(r):
            got = ref_index.get(k, set())
            if got:
                assets |= got
                break
    for lid in [detected.get("lease_id")] + [ln.get("Lease_ID") for ln in lines]:
        if _s(lid) in leases:
            assets.add(leases[_s(lid)]["asset_id"])
    how = "asset"
    if not assets:                                   # the wording: serials / tails printed on the lines
        for ln in lines:
            for tok in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-/]*", _s(ln.get("Description"))):
                if len(inv._norm(tok)) >= 4:
                    assets |= ref_index.get(inv._norm(tok), set())
        how = "asset in the wording"
    lessor = _s(detected.get("lessor"))

    def by_lessor(ids):
        if not lessor:
            return ids
        keep = [i for i in ids if not leases[i]["lessor"] or lessor_match(lessor, leases[i]["lessor"])]
        return keep
    tails = {on_tail.get(x, x) for x in assets}
    direct = by_lessor([i for i, l in leases.items() if l["asset_id"] in assets and in_period(l)])
    via = by_lessor([i for i, l in leases.items() if l["asset_id"] in tails - assets and in_period(l)])
    if len(direct) == 1:
        return {"lease_id": direct[0], "candidates": view(direct), "reason": how}
    if not direct and len(via) == 1:
        return {"lease_id": via[0], "candidates": view(via), "reason": how + " (installed on the aircraft)"}
    if direct or via:
        return {"lease_id": None, "candidates": view(sorted(direct + via)), "reason": "several leases fit"}
    pool = by_lessor([i for i, l in leases.items() if in_period(l)]) if lessor else []
    return {"lease_id": None, "candidates": view(sorted(pool or [i for i, l in leases.items() if in_period(l)])[:20]),
            "reason": "asset not identified"}


# ───────────────────────── invoice list (plan §5.5) ─────────────────────────

def invoice_list(docs: dict, lines: list[dict], ds, f: dict) -> list[dict]:
    """Every invoice document with its leases, assets, categories, months and board status, filtered
    by ``f`` (extract.SEARCH_KEYS, already validated). Newest first."""
    leases = {}
    for r in _sheet(ds, "Leases") if ds is not None else []:
        if _s(r.get("Lease_ID")):
            leases[_s(r.get("Lease_ID"))] = {"asset": _s(r.get("Asset_ID")), "lessor": _s(r.get("Lessor"))}
    by_doc: dict[str, list] = {}
    for ln in lines:
        by_doc.setdefault(_s(ln.get("Doc_ID")), []).append(ln)
    rows = []
    for did, d in docs.items():
        if (d.get("kind") or "Invoice") != "Invoice":
            continue
        lns = by_doc.get(did, [])
        lids = sorted({_s(x.get("Lease_ID")) for x in lns if _s(x.get("Lease_ID"))} | ({_s(d.get("lease_id"))} - {""}))
        assets = sorted({leases.get(l, {}).get("asset") for l in lids} - {None, ""}
                        | ({_s(d.get("asset_id"))} - {""}))
        units = {_s(x.get(c)) for x in lns for c in ("Unit_ID", "Asset_Ref")} - {""}
        units |= {k[1] for k in (legacy_key(_s(x.get("Rate_Label"))) for x in lns) if k is not None and k[1]}
        cats = {line_category(x) for x in lns} - {None}
        meta = doc_meta(d)
        if meta["category"]:
            cats.add(meta["category"])
        dtype = next((doc_type_of(x) for x in lns if _s(x.get("Doc_Type"))), None) or meta["doc_type"]
        months = sorted({line_month(x) for x in lns} - {None}) or ([_month_of_doc(d)] if _month_of_doc(d) else [])
        total = _num(d.get("total_amount"))
        if total is None and lns:
            total = fe.r2(sum(_num(x.get("Amount")) or 0.0 for x in lns))
        st = d.get("status")
        lessor = _s(d.get("lessor")) or next((leases[l]["lessor"] for l in lids if leases.get(l, {}).get("lessor")), "")
        row = {"doc_id": did, "invoice_no": d.get("invoice_no"), "invoice_date": d.get("invoice_date"),
               "lessor": lessor or None, "lease_ids": lids, "assets": assets, "categories": sorted(cats),
               "month_from": _ymd(months[0]) if months else None, "month_to": _ymd(months[-1]) if months else None,
               "status": st, "board_status": BOARD_DOC_STATUS.get(st or "", st), "total_amount": total,
               "currency": d.get("currency") or next((_s(x.get("Currency")) for x in lns if _s(x.get("Currency"))), None),
               "lines": len(lns), "file_name": d.get("file_name"), "uploaded_at": d.get("uploaded_at"),
               "stored": d.get("stored", True), "doc_type": dtype, "doc_type_label": DOC_TYPE_LABEL[dtype],
               "refers_to": next((_s(x.get("Refers_To")) for x in lns if _s(x.get("Refers_To"))), None)
               or meta["refers_to"]}
        hay = " ".join([_s(row["invoice_no"]), _s(row["lessor"]), _s(row["file_name"]), " ".join(lids),
                        " ".join(assets), " ".join(units)]
                       + [" ".join(_s(x.get(c)) for c in ("Description", "Event_ID", "Rate_Label", "Notes"))
                          for x in lns]).lower()
        if f.get("category") and f["category"] not in cats:
            continue
        if f.get("doc_type") and f["doc_type"] != dtype:
            continue
        if f.get("lease_id") and f["lease_id"].lower() not in [l.lower() for l in lids]:
            continue
        if f.get("asset") and inv._norm(f["asset"]) not in {inv._norm(a) for a in set(assets) | units}:
            continue
        if f.get("lessor") and not (f["lessor"].lower() in _s(lessor).lower()
                                    or (lessor and lessor_match(f["lessor"], lessor))):
            continue
        fa, fb = _ms(f.get("from")), _ms(f.get("to"))
        if (fa or fb) and not months:
            continue
        if fa is not None and months[-1] < fa:
            continue
        if fb is not None and months[0] > fb:
            continue
        if f.get("status") and f["status"] not in (row["board_status"], st):
            continue
        amt = abs(total) if total is not None else None
        if f.get("min_amount") is not None and (amt is None or amt < f["min_amount"]):
            continue
        if f.get("max_amount") is not None and (amt is None or amt > f["max_amount"]):
            continue
        if f.get("invoice_no") and f["invoice_no"].lower() not in _s(row["invoice_no"]).lower():
            continue
        if f.get("text") and not all(w in hay for w in f["text"].lower().split()):
            continue
        rows.append(row)
    rows.sort(key=lambda r: (_s(r["invoice_date"]) or _s(r["uploaded_at"]), _s(r["uploaded_at"])), reverse=True)
    return rows
