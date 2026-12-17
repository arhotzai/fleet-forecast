"""
Financial cash-flow engine (phase 1).

``run(ds, proj)`` turns the contract sheets (see ``loader``) plus utilisation and the
technical projection into monthly cash-flow lines (``LINE_COLUMNS``). Idle by default:
no ``Leases`` → empty DataFrame, never raises.

Conventions and assumptions (phase 1 — specs in docs/finance/*.md)
-----------------------------------------------------------------
* Months are keyed by their FIRST day. A lease covers [Delivery_Date, Redelivery_Date]
  (both inclusive); in the first/last month RENT and MR units are prorated by days.
* Rates are kept at full precision; every cash-flow amount is rounded to 2 dp half-up;
  the MR balance accumulates the rounded amounts.
* Sign: ``amount`` > 0 = the lessee pays (RENT, MR_ACCRUAL, ADJ_DEBIT, positive
  EOL_COMP); < 0 = the lessor pays (MR_CLAIM, ADJ_CREDIT, negative EOL_COMP).
  MR_BALANCE is the informational end-of-month reserve balance.
* In-month order: rate → accrual → adjustment → claim → end-of-month balance.
* Utilisation per unit and month (historical_vs_projected.md):
    - a month is HISTORICAL when it ends on/before Config ``As_Of_Date`` normalised to
      month end (so the As_Of month itself is historical). It uses
      ``Historic_Utilization`` (Tail or Unit_ID, Year, Month, FHs, FCs): the unit's own
      rows, else (engine/APU/propeller…) the tail it is installed on (current
      installation — the projection has no installation history). Rows after As_Of are
      ignored. A historical month without a row falls back to the projected month
      (only the As_Of month has one) with a warning, else gets no FH/FC-based accrual.
    - later months use the technical engine's projected utilisation (same builder as the
      projection, ``technical.engine._build_utilisation``; a unit without its own
      Utilization row inherits its tail's) → PROJECTED. Beyond the horizon: no data.
    - MONTH-basis rates need no utilisation.
* Ratio = FH/FC of the (whole) month; FC = 0 → previous month's ratio, else Params
  ``default_ratio``, else the table's lowest ratio. Derate: actual Derate_Pct for that
  Year/Month, else Assumed_Derate_Pct, else mean of the ESN's last 12 actual months,
  else the method's ``default_derate`` (blank → table's lowest derate). A tail-level
  row uses the mean of its installed engines' derate.
* Escalation: rate × (1 + pct/100)^k, k = yearly escalation dates in
  (Rate_Start_Date, month start]; Rate_Start_Date blank → Delivery_Date; Escalation_Date
  blank → anniversary. EOL uses the Redelivery_Date itself.
* MR reserve per (lease, event, unit), starting at 0 at delivery or, with Params
  ``opening_balance``, at the As_Of month from that balance. At every projected shop
  visit of that event on that unit inside the lease (``proj.events``; Event_ID ``LLP``
  matches any LLP replacement) a reimbursable reserve (default Yes) pays
  MR_CLAIM = −min(balance, cap) and the balance resets to 0 (excess forfeited). What is
  left at redelivery is retained by the lessor (noted on the last MR_BALANCE).
* Lease_Events without Unit_ID on an AIRCRAFT lease apply to every unit on that tail
  that carries the event in the projection (e.g. both engines), each with its own reserve.
* APU_HR basis = the APU's own FH; when the APU only inherits its tail's FH, ×
  Params ``apu_hr_per_fh`` (default 1.0).
* EOL_COMP in the redelivery month: used = projected SLSV of the event at the
  redelivery month-end (after any redelivery-condition shop visit the projection adds)
  − Delivery_Condition, × rate at the ratio/derate of max(delivery, last SV)…redelivery,
  escalated to Redelivery_Date. MIRROR keeps the sign; ONE_WAY floors at 0. Redelivery
  before the snapshot or beyond the projection horizon → no line (warning).
* Owned leases (Leased_Owned = Owned) produce nothing.
* Contract-only assets (Asset_ID not in Fleet / Components / Utilization / the
  projection / Historic_Utilization — e.g. a new asset entered with only an Asset_Type):
  RENT and MONTH-basis MR accrual only; FH/FC/APU_HR MR and EOL rows are skipped with
  an INFO issue; no claims (no projected shop visits).

Data platform v0.2 (docs/data-platform/SCHEMA.md §5.4 / §6) — all optional, absent sheets
leave everything above unchanged:
* Lease_Periods: rent per period (each period escalates from its own Period_Start; the
  implicit Period 1 from the Leases header escalates from Delivery_Date as before). A month
  straddling two periods gets one prorated RENT line per period.
* Lease_Events.Period_No: a row with Period_No applies only to months in that period; a
  blank Period_No applies to every period without its own row. All rows of one
  (lease, event, unit) share ONE reserve. A month belongs to the period containing its
  first lease day.
* Rate_History: for a month, the latest row (same lease/event, Unit_ID = the unit or blank,
  Period_No blank or = the month's period) whose Effective_From month ≤ month sets the base
  rate (Rate, or the method on the row's Rate_Table_ID). Contract escalation continues from
  that rate: escalation dates strictly after Effective_From count. Before the first row the
  contract rate applies.
* MR_Opening_Balances: reserve starts at Balance at the close of As_Of_Date; accrual resumes
  the month after As_Of_Date's month. An MR_BALANCE line (Tag actual) shows the opening.
* MR_Ledger: in a historical month (≤ As_Of month) with ledger rows for the reserve the
  rows replace the computed accrual/adjustment (Tag actual). Accrual → MR_ACCRUAL;
  Payment → MR_ACCRUAL when no Accrual row that month, else informational MR_PAYMENT;
  Claim / Reimbursement → MR_CLAIM (−|amount|); Adjustment → ADJ_DEBIT / ADJ_CREDIT.
  Rows on/before the opening date or after As_Of are ignored (INFO).
* Every line carries period_no, line_type (Rent / MR / EOL / Adjustment / Claim / Payment /
  Balance), balance_after (MR reserve after the line) and tag (actual / computed /
  projected: months ≤ As_Of month are computed, later months projected).
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

import numpy as np
import pandas as pd

from fleet_erp.financial import base
from fleet_erp.financial.interp import escalate, escalation_dates, escalation_schedule, frequency_months, lowest_ratio
from fleet_erp.financial.loader import FinanceModel, load as load_model

LINE_COLUMNS = ["month", "lease_id", "asset_id", "unit_id", "event_id", "type", "amount",
                "currency", "units", "rate", "ratio", "derate", "source", "note",
                # data platform v0.2 (SCHEMA §6) — additive
                "period_no", "line_type", "balance_after", "tag"]
_TYPE_ORDER = {"RENT": 0, "RENT_REDUCTION": 0.5, "MR_ACCRUAL": 1, "ADJ_DEBIT": 2, "ADJ_CREDIT": 2,
               "LESSOR_CONTRIBUTION": 2.9, "MR_CLAIM": 3, "MR_REIMBURSEMENT": 3.5, "MR_PAYMENT": 3.5, "MR_BALANCE": 4, "EOL_COMP": 5}
# engine type → SCHEMA §5.5 / §7 Line_Type (what an invoice line is matched on)
LINE_TYPE = {"RENT": "Rent", "RENT_REDUCTION": "Rent", "MR_ACCRUAL": "MR", "MR_PAYMENT": "Payment", "MR_CLAIM": "Claim",
             "MR_REIMBURSEMENT": "Reimbursement", "LESSOR_CONTRIBUTION": "Contribution",
             "MR_BALANCE": "Balance", "ADJ_DEBIT": "Adjustment", "ADJ_CREDIT": "Adjustment",
             "EOL_COMP": "EOL"}


@dataclass
class FinanceResult:
    model: FinanceModel
    lines: pd.DataFrame
    issues: list[tuple[str, str]] = field(default_factory=list)
    flags: list[dict] = field(default_factory=list)     # consistency items found while computing (C10)

    @property
    def active(self) -> bool:
        return self.model.active


def empty_lines() -> pd.DataFrame:
    return pd.DataFrame(columns=LINE_COLUMNS)


def _ms(d) -> pd.Timestamp:
    return pd.Timestamp(d).normalize().replace(day=1)


def r2(x) -> float:
    """Round half-up to 2 dp (money)."""
    return float(Decimal(repr(float(x))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _f(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(x) else x


# ─────────────────────────────────────────────────────────────
# Context: as-of, utilisation, derate, unit ↔ tail
# ─────────────────────────────────────────────────────────────

class _Ctx:
    def __init__(self, ds, proj, fm: FinanceModel):
        from fleet_erp.technical import engine as tech
        self.fm = fm
        self.proj = proj
        self.ds = ds
        self._llp_parts = None
        cfg = tech._config(ds)
        d = pd.to_datetime(cfg.get("As_Of_Date"), errors="coerce")
        self.as_of = (pd.Timestamp.today() if pd.isna(d) else pd.Timestamp(d)).normalize()
        self.as_of_month = _ms(self.as_of)        # months ≤ this are HISTORICAL
        # Config MR_Without_Utilisation = Yes → MONTH-basis MR also accrues in months without utilisation
        self.month_without_util = str(cfg.get("MR_Without_Utilisation") or "").strip().lower() in ("yes", "true", "1", "y")
        self.issues: list[tuple[str, str]] = []
        self.flags: list[dict] = []
        self.rh_checked: dict = {}
        self._warned_missing: set = set()
        # past shop visits (Event_History, Event_Date ≤ As_Of) → computed claims in history
        self._visits: dict[tuple[str, str], set] = {}
        self._costs: dict[tuple[str, str, pd.Timestamp], float] = {}     # actual shop-visit cost
        try:
            from fleet_erp.consistency import event_history
            for e in event_history(ds):
                if e["date"] is not None and e["date"] <= self.as_of:
                    self._visits.setdefault((e["unit_id"], e["event_id"]), set()).add(_ms(e["date"]))
                    if e.get("cost") is not None:
                        k = (e["unit_id"], e["event_id"], _ms(e["date"]))
                        self._costs[k] = self._costs.get(k, 0.0) + float(e["cost"])
        except Exception:
            self._visits, self._costs = {}, {}
        self.engines_on: dict[str, list[str]] = {}
        try:
            from fleet_erp.financial import provisions as _pv
            self.provisions = _pv.load(ds)
        except Exception:
            self.provisions = None

        # unit → installed tail
        self.tail_of: dict[str, str] = {}
        fleet = ds.get("Fleet")
        if fleet is not None and not fleet.empty and "Tail" in fleet.columns:
            for _, r in fleet.iterrows():
                t = str(r.get("Tail") or "").strip()
                for c in ("LHENG_ESN", "RHENG_ESN", "APU_SN"):
                    v = r.get(c)
                    if t and pd.notna(v) and str(v).strip():
                        self.tail_of[str(v).strip()] = t
                        if c != "APU_SN":
                            self.engines_on.setdefault(t, []).append(str(v).strip())
        comp = ds.get("Components")
        if comp is not None and not comp.empty and "Installed_On_Tail" in comp.columns:
            idc = "Component_ID" if "Component_ID" in comp.columns else "Unit_ID"
            for _, r in comp.iterrows():
                u, t = r.get(idc), r.get("Installed_On_Tail")
                if pd.notna(u) and pd.notna(t) and str(t).strip():
                    self.tail_of.setdefault(str(u).strip(), str(t).strip())

        # assets the fleet database / projection knows; anything else is contract-only
        self.known: set[str] = set(self.tail_of) | set(self.tail_of.values())
        if fleet is not None and not fleet.empty and "Tail" in fleet.columns:
            self.known |= {str(t).strip() for t in fleet["Tail"].dropna()}
        if comp is not None and not comp.empty:
            for c in ("Component_ID", "Unit_ID"):
                if c in comp.columns:
                    self.known |= {str(t).strip() for t in comp[c].dropna()}
        ut = ds.get("Utilization")
        if ut is not None and not ut.empty and "Unit_ID" in ut.columns:
            self.known |= {str(t).strip() for t in ut["Unit_ID"].dropna()}
        self.known |= {str(x.get("unit_id")) for x in (getattr(proj, "unit_series", None) or [])}

        # projected utilisation, keyed by month start
        self.proj_util: dict[str, dict[pd.Timestamp, tuple[float, float]]] = {}
        if proj is not None and getattr(proj, "dates", None):
            as_of_me = (self.as_of + pd.offsets.MonthEnd(0)).normalize()
            umap = tech._build_utilisation(ds, list(proj.dates), as_of_me)
            for uid, u in umap.items():
                self.proj_util[uid] = {_ms(dt): (float(fh), float(fc))
                                       for dt, fh, fc in zip(u.dates, u.fh, u.fc)}

        # historical utilisation
        self.hist: dict[str, dict[pd.Timestamp, tuple[float, float]]] = {}
        h = ds.get("Historic_Utilization")
        late = 0
        if h is not None and not h.empty:
            for rec in h.to_dict("records"):
                uid = rec.get("Unit_ID")
                if pd.isna(uid) if not isinstance(uid, str) else not uid.strip():
                    uid = rec.get("Tail")
                if uid is None or (not isinstance(uid, str) and pd.isna(uid)):
                    continue
                y, m = _f(rec.get("Year")), _f(rec.get("Month"))
                if y is None or m is None or not 1 <= int(m) <= 12:
                    continue
                fh = _f(rec.get("FHs", rec.get("FH"))) or 0.0
                fc = _f(rec.get("FCs", rec.get("FC"))) or 0.0
                key = pd.Timestamp(int(y), int(m), 1)
                if key > self.as_of_month:
                    late += 1
                    continue
                cur = self.hist.setdefault(str(uid).strip(), {})
                ofh, ofc = cur.get(key, (0.0, 0.0))
                cur[key] = (ofh + fh, ofc + fc)

        self.known |= set(self.hist)          # actual utilisation also makes it computable
        if late:
            self.issues.append(("WARNING", f"Historic_Utilization: {late} row(s) after As_Of_Date "
                                           "ignored (the snapshot defines the cut)."))

        # derate fallbacks
        self.derate_last12: dict[str, float] = {}
        for uid, d in fm.derate_actual.items():
            vals = [d[k] for k in sorted(d)[-12:]]
            if vals:
                self.derate_last12[uid] = float(np.mean(vals))

    def off_share(self, uid: str, m: pd.Timestamp) -> float:
        """Share of month m the unit spends in the shop (projected events with TAT_Days): its own
        events, and airframe events of the aircraft it is on (aircraft on the ground)."""
        if not hasattr(self, "_off"):
            from fleet_erp.technical import engine as tech
            self._off = {}
            ev = getattr(self.proj, "events", None)
            if ev is not None and not ev.empty and "TAT_Days" in ev.columns:
                for _, e in ev[pd.to_numeric(ev["TAT_Days"], errors="coerce").fillna(0) > 0].iterrows():
                    s0 = pd.Timestamp(e["Date"]).normalize()
                    s1 = s0 + pd.Timedelta(days=int(e["TAT_Days"]))
                    keys = [str(e.get("Unit_ID"))]
                    if str(e.get("Unit_Kind")) == "AIRFRAME":
                        keys.append("TAIL:" + str(e.get("Tail")))
                    for k in keys:
                        self._off.setdefault(k, []).append((s0, s1))
        from fleet_erp.technical import engine as tech
        tail = self.tail_of.get(uid) or uid
        return tech.off_union(m, m + pd.offsets.MonthBegin(1), self._off.get(uid, []) + self._off.get("TAIL:" + tail, []))

    def util(self, uid: str, m: pd.Timestamp):
        """(fh, fc, source, inherited) for one unit/month, or None when no data."""
        tail = self.tail_of.get(uid)
        if m <= self.as_of_month:
            for k in (uid, tail):
                if k and m in self.hist.get(k, {}):
                    fh, fc = self.hist[k][m]
                    return fh, fc, "HISTORICAL", k != uid
        for k in (uid, tail):
            if k and m in self.proj_util.get(k, {}):
                fh, fc = self.proj_util[k][m]
                off = self.off_share(uid, m) if m > self.as_of_month else 0.0
                if off:                                   # in the shop: no flying, no flight-based MR
                    fh, fc = fh * (1 - off), fc * (1 - off)
                if m <= self.as_of_month and self.hist and (uid, m) not in self._warned_missing:
                    self._warned_missing.add((uid, m))
                    self.issues.append(("WARNING", f"{uid}: missing history {m:%Y-%m} — projected "
                                                   "utilisation used."))
                return fh, fc, "PROJECTED", k != uid
        return None

    def history_cost(self, uid: str, eid: str, m: pd.Timestamp):
        """Actual cost of the shop visit(s) of this unit/event in month m (Event_History.Cost)."""
        if eid.upper() == "LLP":
            vals = [c for (u, e, mm), c in self._costs.items() if u == uid and e.startswith("LLP_") and mm == m]
            return sum(vals) if vals else None
        return self._costs.get((uid, eid, m))

    def llp_parts(self) -> dict:
        if self._llp_parts is None:
            from fleet_erp.technical import engine as tech
            try:
                self._llp_parts = tech.llp_parts(self.ds)
            except Exception:
                self._llp_parts = {}
        return self._llp_parts

    def llp_replacements(self, uid: str, m: pd.Timestamp, hist: bool, rd=None) -> list[dict]:
        """LLPs of one engine / APU replaced in month m: Event_History (history) or the projection."""
        out = []
        if hist:
            for (u, e), months in self._visits.items():
                if u == uid and e.upper().startswith("LLP_") and m in months:
                    out.append({"event_id": e, "name": e, "cost": self._costs.get((u, e, m)), "actual": True})
            return out
        ev = getattr(self.proj, "events", None)
        if ev is None or ev.empty or "Unit_ID" not in ev.columns:
            return out
        for _, r in ev.iterrows():
            e = str(r.get("Event_ID"))
            late = rd is not None and m == rd and _ms(r.get("Date")) <= rd < _done(r)     # back after redelivery
            if str(r.get("Unit_ID")) == uid and e.upper().startswith("LLP_") and (_done(r) == m or late):
                c = r.get("Est_Cost") if "Est_Cost" in ev.columns else None
                out.append({"event_id": e, "name": str(r.get("Event") or e),
                            "cost": None if c is None or pd.isna(c) else float(c), "actual": False})
        return out

    def units_on(self, tail: str) -> set:
        """Unit serials projected on an aircraft (engines, APU, landing gear …)."""
        if not hasattr(self, "_units_on"):
            self._units_on = {}
            for s_ in (getattr(self.proj, "unit_series", None) or []):
                self._units_on.setdefault(str(s_.get("tail")), set()).add(str(s_.get("unit_id")))
        return self._units_on.get(tail, set())

    def history_visits(self, uid: str, eid: str) -> set:
        if eid.upper() == "LLP":
            return set().union(*[v for (u, e), v in self._visits.items()
                                 if u == uid and e.startswith("LLP_")] or [set()])
        return set(self._visits.get((uid, eid), set()))

    def derate(self, uid: str, m: pd.Timestamp):
        if uid in self.engines_on and not self._has_derate(uid):
            vals = [self.derate(e, m) for e in self.engines_on[uid]]
            vals = [v for v in vals if v is not None]
            return float(np.mean(vals)) if vals else None
        act = self.fm.derate_actual.get(uid, {}).get((m.year, m.month))
        if act is not None:
            return act
        if uid in self.fm.derate_assumed:
            return self.fm.derate_assumed[uid]
        return self.derate_last12.get(uid)

    def _has_derate(self, uid):
        return uid in self.fm.derate_actual or uid in self.fm.derate_assumed


# ─────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────

def _lease_months(lease) -> list[tuple[pd.Timestamp, float]]:
    """[(month_start, fraction of the month's days inside [delivery, redelivery])]."""
    return _span_months(lease["delivery"], lease["redelivery"])


def _span_months(dlv, rdl) -> list[tuple[pd.Timestamp, float]]:
    out = []
    m = _ms(dlv)
    while m <= _ms(rdl):
        dim = calendar.monthrange(m.year, m.month)[1]
        nxt = m + pd.DateOffset(months=1)
        a, b = max(m, dlv), min(nxt, rdl + pd.Timedelta(days=1))
        frac = max(0.0, (b - a).days / dim)
        out.append((m, frac))
        m = nxt
    return out


def covers(lev) -> list[str]:
    """Events a combined (umbrella) rate covers — Params {"covers": ["NOSE_LG", "MLG_LH", "MLG_RH"]}:
    one reserve accrues for all of them and a shop visit of any of them is claimed from it."""
    c = (lev.get("params") or {}).get("covers") or []
    if isinstance(c, str):
        c = [x.strip() for x in c.replace(";", ",").split(",")]
    return [str(x).strip() for x in c if str(x).strip()]


def _done(e):
    """Month a projected shop visit is claimed: when the unit is back in service (Return_Date =
    Date + TAT_Days), else its date."""
    d = e.get("Return_Date") if hasattr(e, "get") else None
    if d is None or (not isinstance(d, str) and pd.isna(d)):
        d = e.get("Date")
    return _ms(d)


def _pool_visits(ctx, lease, uid, ids) -> dict:
    """Month → covered events with a shop visit that month (projected + Event_History), on the
    asset of the lease (any unit on that tail) or on the unit itself."""
    want = {i.upper() for i in ids}
    tail = lease["asset_id"]
    out: dict = {}
    ev = getattr(ctx.proj, "events", None)
    if ev is not None and not ev.empty and "Event_ID" in ev.columns:
        for _, e in ev.iterrows():
            eid = str(e.get("Event_ID"))
            if eid.upper() in want and (str(e.get("Tail")) == tail or str(e.get("Unit_ID")) in (uid, tail)):
                m = _done(e)
                rd = _ms(lease["redelivery"])
                if _ms(e.get("Date")) <= rd < m:       # started in the lease, back after redelivery
                    m = rd
                out.setdefault(m, set()).add(eid)
    for (u, e), months in ctx._visits.items():
        if e.upper() in want and (u in (uid, tail) or u in ctx.units_on(tail)):
            for m in months:
                out.setdefault(m, set()).add(e)
    return out


def _event_kind(ctx, eid: str) -> str:
    """Unit_Kind of an event (Events sheet), '' when unknown."""
    if ctx is None:
        return ""
    if not hasattr(ctx, "_ev_kind"):
        ctx._ev_kind = {}
        ev = ctx.ds.get("Events") if getattr(ctx, "ds", None) is not None else None
        if ev is not None and not ev.empty and "Event_ID" in ev.columns and "Unit_Kind" in ev.columns:
            for _, r in ev.iterrows():
                ctx._ev_kind.setdefault(str(r["Event_ID"]).strip().upper(), str(r["Unit_Kind"] or "").strip().upper())
    return ctx._ev_kind.get(eid.upper(), "")


def _unit_kinds_types(ctx, lease, uid: str, eid: str) -> list[tuple[str, str]]:
    """(Unit_Kind, Unit_Type) candidates of a unit for an Event_Costs lookup, most reliable first:
    Components, the projection's events, the Fleet record (airframe = its Aircraft_Family; the
    event's own kind from Events, e.g. landing gear on the tail), the lease's Asset_Type."""
    if not hasattr(ctx, "_ec_units"):
        comp, fleet = {}, {}
        c = ctx.ds.get("Components") if getattr(ctx, "ds", None) is not None else None
        if c is not None and not c.empty and "Unit_Type" in c.columns:
            idc = "Component_ID" if "Component_ID" in c.columns else "Unit_ID"
            for _, r in c.iterrows():
                if pd.notna(r.get(idc)):
                    comp[str(r.get(idc)).strip()] = (str(r.get("Unit_Kind") or "").strip(), str(r.get("Unit_Type") or "").strip())
        f = ctx.ds.get("Fleet") if getattr(ctx, "ds", None) is not None else None
        if f is not None and not f.empty and "Tail" in f.columns:
            for _, r in f.iterrows():
                if pd.notna(r.get("Tail")):
                    fam = r.get("Aircraft_Family")
                    fleet[str(r.get("Tail")).strip()] = "" if fam is None or pd.isna(fam) else str(fam).strip()
        proj = {}
        ev = getattr(ctx.proj, "events", None)
        if ev is not None and not ev.empty and {"Unit_ID", "Unit_Kind", "Unit_Type"} <= set(ev.columns):
            for _, r in ev[["Unit_ID", "Unit_Kind", "Unit_Type"]].drop_duplicates().iterrows():
                proj.setdefault(str(r["Unit_ID"]), (str(r["Unit_Kind"] or ""), str(r["Unit_Type"] or "")))
        ctx._ec_units = (comp, fleet, proj)
    comp, fleet, proj = ctx._ec_units
    ek = _event_kind(ctx, eid)
    out: list[tuple[str, str]] = []
    for kt in (comp.get(uid), proj.get(uid)):
        if kt:
            out += [kt] + ([(ek, kt[1])] if ek else [])
    types = [fleet[uid]] if uid in fleet and fleet[uid] else []
    if uid == lease.get("asset_id") and lease.get("asset_type"):
        types.append(str(lease["asset_type"]))
    for t in types:
        out += ([(ek, t)] if ek else []) + [("AIRFRAME", t)]
    return list(dict.fromkeys((k, t) for k, t in out if k))


def _table_cost(ctx, lease, uid: str, eids, m: pd.Timestamp, pool: bool):
    """Visit cost from Event_Costs (docs/finance/CASHFLOW_INVOICE_PLAN.md §1): the sum over the
    events of the visit, each on the first unit (the reserve's unit, the tail, the units on it)
    with an active row. → (amount, currency) or None (no sheet / no active row)."""
    from fleet_erp.financial import event_costs as ec
    if not hasattr(ctx, "_ec_rows"):
        try:
            ctx._ec_rows = ec.rows(ctx.ds)
        except Exception:
            ctx._ec_rows = []
    if not ctx._ec_rows:
        return None
    tail = lease.get("asset_id")
    units = list(dict.fromkeys([uid] + ([tail] if pool and tail else [])
                               + (sorted(ctx.units_on(tail)) if pool and tail else [])))
    total, cur, hit = 0.0, "", False
    for e in sorted(eids):
        for u in units:
            got = next((x for k, t in _unit_kinds_types(ctx, lease, u, e)
                        if (x := ec.event_cost(ctx._ec_rows, k, t, e, m.year)) is not None), None)
            if got is not None:
                total += got[0]
                cur = cur or got[1]
                hit = True
                break
    return (r2(total), cur) if hit else None


def _units_for(lev, lease, proj, issues, ctx=None) -> list[str]:
    if lev["unit_id"]:
        return [lev["unit_id"]]
    if lease["asset_kind"] != "AIRCRAFT":
        return [lease["asset_id"]]
    if covers(lev):                       # combined rate: one reserve on the aircraft
        return [lease["asset_id"]]
    tail, eid = lease["asset_id"], lev["event_id"]
    found: list[str] = []
    for s in (getattr(proj, "unit_series", None) or []):
        if s.get("tail") != tail:
            continue
        sid = str(s.get("event_id"))
        if sid == eid or (eid.upper() == "LLP" and sid.startswith("LLP_")):
            if s["unit_id"] not in found:
                found.append(s["unit_id"])
    if not found and ctx is not None:
        # nothing projected for this event: the units of the event's kind installed on the aircraft
        k = _event_kind(ctx, eid)
        if k == "ENGINE":
            found = list(ctx.engines_on.get(tail, []))
        elif k == "APU":
            fl = ctx.ds.get("Fleet")
            if fl is not None and not fl.empty and "APU_SN" in fl.columns and "Tail" in fl.columns:
                found = [str(v).strip() for v in fl.loc[fl["Tail"].astype(str).str.strip() == tail, "APU_SN"] if pd.notna(v) and str(v).strip()][:1]
        if found:
            issues.append(("INFO", f"Lease {lease['lease_id']} event {eid}: not projected on {tail} — "
                                   f"charged on the installed {k.lower()} unit(s) {', '.join(found)}."))
    if not found:
        found = [tail]
        if proj is not None:
            issues.append(("INFO", f"Lease {lease['lease_id']} event {eid}: no projected unit on "
                                   f"{tail} carries this event — charged against the airframe."))
    return found


def _sv_months(proj, uid, eid) -> set[pd.Timestamp]:
    ev = getattr(proj, "events", None)
    if ev is None or ev.empty or "Unit_ID" not in ev.columns:
        return set()
    sel = ev[ev["Unit_ID"].astype(str) == str(uid)]
    ids = sel["Event_ID"].astype(str)
    if eid.upper() == "LLP":
        sel = sel[ids.str.startswith("LLP_")]
    else:
        sel = sel[ids == eid]
    return {_done(r) for _, r in sel.iterrows()}


def _rate_fn(lev, fm):
    meth = base.get(lev["method"])
    table = fm.rate_tables.get(lev["rate_table_id"], []) if lev["rate_table_id"] else []
    low = _f((lev["params"] or {}).get("default_ratio"))
    if low is None:
        low = lowest_ratio(table)

    def fn(ratio, derate):
        return float(meth.compute({"rate": lev["rate"], "table": table,
                                   "ratio": low if ratio is None else ratio,
                                   "derate": derate, "params": lev["params"]}))
    return fn, low


def _num(v):
    try:
        f = float(str(v).replace(",", ".")) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None
    return None if f is None or np.isnan(f) else f


def _date_or(v, default):
    try:
        return pd.Timestamp(v) if v not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _factor(lev, lease, m):
    """Escalation factor for a month start (or a one-off date)."""
    return escalate(1.0, lev["rate_start"] or lease["delivery"], lev["esc_date"],
                    lev["esc_pct"], m, lev.get("esc_freq"), escalation_schedule(lev["params"]))


def _basis_units(basis, fh, fc):
    if basis == "FC":
        return fc
    return fh   # FH and APU_HR (the APU's own hours); MONTH handled by caller


def _line(lease, uid, eid, **kw):
    row = {c: None for c in LINE_COLUMNS}
    row.update({"lease_id": lease["lease_id"], "asset_id": lease["asset_id"],
                "unit_id": uid, "event_id": eid, "currency": lease["currency"], "note": ""})
    row.update(kw)
    return row


# ─────────────────────────────────────────────────────────────
# Mechanisms
# ─────────────────────────────────────────────────────────────

def _periods(lease, ctx) -> list[dict]:
    return ctx.fm.periods.get(lease["lease_id"]) or [{
        "period_no": 1, "start": lease["delivery"], "end": lease["redelivery"],
        "rent": lease["monthly_rent"], "currency": lease["currency"],
        "esc_pct": lease["rent_esc_pct"], "esc_date": lease["rent_esc_date"],
        "esc_freq": lease.get("rent_esc_freq"), "implicit": True}]


def _period_at(periods, d) -> int | None:
    for p in periods:
        if p["start"] <= d <= p["end"]:
            return p["period_no"]
    return None


def _month_period(lease, periods, m) -> int | None:
    """Period of a month = the period containing its first lease day."""
    return _period_at(periods, max(m, lease["delivery"]))


def _rent_lines(lease, ctx) -> list[dict]:
    out = []
    for p in _periods(lease, ctx):
        if not p["rent"]:
            continue
        base = lease["delivery"] if p.get("implicit") else p["start"]
        for m, frac in _span_months(p["start"], p["end"]):
            if frac <= 0:
                continue
            rate = escalate(p["rent"], base, p["esc_date"], p["esc_pct"], m, p.get("esc_freq"))
            out.append(_line(lease, None, None, month=m, type="RENT", amount=r2(rate * frac),
                             units=frac, rate=rate, currency=p.get("currency") or lease["currency"],
                             period_no=p["period_no"],
                             source="HISTORICAL" if m <= ctx.as_of_month else "PROJECTED",
                             note="" if frac == 1 else "prorated part month"))
    return out


# ── Lease_Events variants per period, Rate_History, opening balances, ledger ──

def _variant(levs, pno):
    """Lease_Events row governing period ``pno`` (own Period_No row first, else blank Period_No)."""
    for v in levs:
        if v.get("period_no") is not None and v["period_no"] == pno:
            return v
    for v in levs:
        if v.get("period_no") is None:
            return v
    return None


def _slices(lease, periods, levs, start_date=None) -> list[dict]:
    """Lease month slices (lease_periods.md step 3): one per month × period with days > 0,
    clipped to [start_date, …] (opening balance) and to the delivery/redelivery window."""
    out = []
    dlv, rdl = lease["delivery"], lease["redelivery"]
    m = _ms(dlv)
    while m <= _ms(rdl):
        dim = calendar.monthrange(m.year, m.month)[1]
        me = m + pd.Timedelta(days=dim - 1)
        for p in periods:
            a = max(m, p["start"], dlv)
            if start_date is not None:
                a = max(a, start_date)
            b = min(me, p["end"], rdl)
            if b < a:
                continue
            v = _variant(levs, p["period_no"])
            if v is None:
                continue
            out.append({"month": m, "period_no": p["period_no"], "frac": ((b - a).days + 1) / dim,
                        "d": max(m, p["start"], dlv), "lev": v})
        m = m + pd.DateOffset(months=1)
    return out


# ── Rate_History (rate_history.md) ──

def _rh_rows(fm, lease, eid, lev_unit, uid) -> list[dict]:
    """Rows keyed like the Lease_Events row (blank Unit_ID ↔ blank) or naming the unit itself."""
    return [r for r in fm.rate_history
            if r["lease_id"] == lease["lease_id"] and r["event_id"] == eid
            and (r["unit_id"] == (lev_unit or "") or (r["unit_id"] and r["unit_id"] == uid))]


def _rh_usable(r, lev, lease, ctx) -> str | None:
    """'' = usable as a rate; 'provisional' = billed true-up rate (3c); None = excluded."""
    key = (id(r), id(lev))
    if key in ctx.rh_checked:
        return ctx.rh_checked[key]
    where = (f"Rate_History {lease['lease_id']}/{r['event_id']}/{r['unit_id'] or '-'} "
             f"{r['effective_from']:%Y-%m-%d}")
    meth = base.get(lev["method"])
    res: str | None = ""
    if r["basis"] and r["basis"] != lev["basis"]:
        ctx.issues.append(("ERROR", f"{where}: Basis {r['basis']} ≠ Lease_Events Basis {lev['basis']} — "
                                    "row excluded."))
        res = None
    elif r["currency"] and r["currency"] != lease["currency"]:
        ctx.issues.append(("ERROR", f"{where}: Currency {r['currency']} ≠ lease currency "
                                    f"{lease['currency']} — row excluded."))
        res = None
    elif r["period_no"] is not None and r["period_no"] not in {p["period_no"] for p in
                                                                ctx.fm.periods.get(lease["lease_id"], [])}:
        ctx.issues.append(("WARNING", f"{where}: Period_No {r['period_no']} is not on the lease — row "
                                      "excluded (C07)."))
        res = None
    elif meth is not None and meth.uses_table:
        if r["rate_table_id"]:
            if r["rate"] is not None:
                ctx.issues.append(("WARNING", f"{where}: both Rate and Rate_Table_ID — {lev['method']} uses "
                                              "the table."))
            res = ""
        elif r["rate"] is not None and lev["adjustment_method"] == "ANNUAL_TRUE_UP" \
                and lev["adjustment_date"] is not None:
            res = "provisional"
        else:
            ctx.issues.append(("WARNING", f"{where}: table-based event needs Rate_Table_ID; record billed "
                                          "amounts in MR_Ledger — row ignored."))
            res = None
    else:
        if r["rate"] is None:
            ctx.issues.append(("WARNING", f"{where}: {lev['method']} needs a Rate — row ignored."))
            res = None
        elif r["rate_table_id"]:
            ctx.issues.append(("WARNING", f"{where}: both Rate and Rate_Table_ID — {lev['method']} uses "
                                          "the Rate."))
    ctx.rh_checked[key] = res
    return res


def _next_adjustment(lev, after):
    a = lev["adjustment_date"]
    n = 0
    while n < 300:
        d = a + pd.DateOffset(years=n)
        if d > after:
            return d
        n += 1
    return None


def _rh_at(rows, d, pno, lev, lease, ctx):
    """Latest usable row H with Effective_From ≤ d (RH steps 1, 3, 3c)."""
    best = None
    for r in rows:
        if r["effective_from"] > d:
            continue
        if r["period_no"] is not None and r["period_no"] != pno:
            continue
        kind = _rh_usable(r, lev, lease, ctx)
        if kind is None:
            continue
        if kind == "provisional":
            nxt = _next_adjustment(lev, r["effective_from"])
            if nxt is not None and d >= nxt:
                continue          # billed provisional expired at the next adjustment date
        k = (r["effective_from"], 1 if r["unit_id"] else 0, r.get("row", 0))
        if best is None or k > best[0]:
            best = (k, r)
    return None if best is None else best[1]


def _rh_rate(rh, lev, fm, lease, ratio, derate, at, low):
    """rate = base(H) × (1 + esc)^k_H, k_H = #{Dₙ : E_H < Dₙ ≤ at}."""
    meth = base.get(lev["method"])
    if rh["rate_table_id"] and meth is not None and meth.uses_table:
        b = float(meth.compute({"rate": rh["rate"], "table": fm.rate_tables.get(rh["rate_table_id"], []),
                                "ratio": low if ratio is None else ratio, "derate": derate,
                                "params": lev["params"]}))
    elif rh["rate"] is not None:
        b = rh["rate"]
    else:
        return None
    freq = rh.get("esc_freq") or lev.get("esc_freq")
    step = frequency_months(freq)
    esc_date = lev["esc_date"] or ((lev["rate_start"] or lease["delivery"]) + pd.DateOffset(months=step or 12))
    return escalate(b, rh["effective_from"], esc_date, lev["esc_pct"], at, freq,
                    escalation_schedule(lev["params"]))


def _rows_for(rows, lev_unit, uid, n_units):
    """MR_Opening_Balances / MR_Ledger rows of one reserve: Unit_ID = the unit, or blank when the
    Lease_Events row has a blank Unit_ID and covers a single unit."""
    return [r for r in rows
            if (r["unit_id"] and r["unit_id"] == uid)
            or (not r["unit_id"] and not lev_unit and n_units == 1)]


def _month_rows(lev, lease, uid, ctx, low, issues, start=None, only=None, slices=None):
    """Per lease month (or per given slice): utilisation, ratio, derate, units, escalation factor."""
    rows, prev_ratio, missing = [], None, 0
    apu_k = _f((lev["params"] or {}).get("apu_hr_per_fh")) or 1.0
    # no accrual before the rate applies (Rate_Start_Date); none either in months without utilisation
    rs = lev.get("rate_start")
    first = _ms(rs) if rs is not None else None
    if slices is None:
        slices = [{"month": m, "frac": frac, "d": max(m, lease["delivery"]), "period_no": None}
                  for m, frac in _lease_months(lease)]
    for sl in slices:
        m, frac = sl["month"], sl["frac"]
        if frac <= 0 or (start is not None and m < start) or (only is not None and m not in only):
            continue
        if first is not None and m < first:
            continue
        u = ctx.util(uid, m)
        if u is None and not (lev["basis"] == "MONTH" and ctx.month_without_util):
            missing += 1
            continue
        fh, fc, src, inherited = u if u is not None else (
            0.0, 0.0, "HISTORICAL" if m <= ctx.as_of_month else "PROJECTED", False)
        note = ""
        if fc > 0:
            ratio = fh / fc
        else:
            ratio = prev_ratio if prev_ratio is not None else low
            if fh > 0:
                note = "ratio undefined (FC = 0)"
        prev_ratio = ratio
        if lev["basis"] == "MONTH":
            units = frac
        elif lev["basis"] == "FC":
            units = fc * frac
        elif lev["basis"] == "APU_HR" and inherited:
            units = fh * apu_k * frac
        else:
            units = fh * frac
        rows.append({"month": m, "fh": fh * frac, "fc": fc * frac, "ratio": ratio,
                     "derate": ctx.derate(uid, m), "units": units, "frac": frac,
                     "d": sl["d"], "period_no": sl["period_no"],
                     "factor": _factor(lev, lease, m), "source": src, "note": note})
    if missing:
        issues.append(("WARNING", f"Lease {lease['lease_id']} {lev['event_id']} {uid}: no utilisation "
                                  f"for {missing} lease month(s) — no MR accrued there."))
    return rows


def _flag(ctx, code, severity, sheet, key, field, file_value, derived_value, message):
    ctx.flags.append({"code": code, "severity": severity, "sheet": sheet, "key": key, "field": field,
                      "file_value": file_value, "derived_value": derived_value, "db_value": None,
                      "message": message})


def _mr_lines(levs, lease, uid, ctx, issues, n_units: int = 1) -> list[dict]:
    """One MR reserve (lease, event, unit) across all periods — opening_balances_and_ledger.md,
    lease_periods.md, rate_history.md, mr_accrual_and_claims.md."""
    if isinstance(levs, dict):
        levs = [levs]
    fm = ctx.fm
    lev0 = levs[0]
    if lev0.get("currency"):                  # a rate in its own currency: reserve, claims and checks in it
        lease = {**lease, "currency": lev0["currency"]}
    eid, lid, lev_unit = lev0["event_id"], lease["lease_id"], lev0["unit_id"]
    periods = _periods(lease, ctx)
    key = f"{lid}|{eid}|{uid}"

    # LLP rate (docs: Params llp_source "catalog" → Σ catalogue price ÷ (limit × (1 − stub %)) of the
    # unit's LLPs; llp_reserve "per_llp" | "pooled" → a replacement draws its own cost)
    p0 = lev0["params"] or {}
    llp_src = str(p0.get("llp_source") or "").lower() if eid.upper() == "LLP" else ""
    llp_use = str(p0.get("llp_reserve") or "").lower() if eid.upper() == "LLP" else ""
    llp = None
    if llp_src or llp_use:
        from fleet_erp.technical import engine as tech
        y0 = _date_or(lev0.get("rate_start"), None) or lease["delivery"]
        y0 = int(pd.Timestamp(y0).year)
        raw_parts = ctx.llp_parts().get(uid, [])
        llp = tech.llp_rate(raw_parts, p0.get("stub_pct"), y0)       # catalogue prices of the start year
        if llp["missing"]:
            issues.append(("WARNING", f"Lease {lid} LLP {uid}: no catalogue price or limit for "
                                      f"{', '.join(llp['missing'])} — left out of the LLP rate."))
        other = {x["currency"] for x in llp["parts"] if x.get("currency") and x["currency"] != lease["currency"]}
        if other:
            issues.append(("WARNING", f"Lease {lid} LLP {uid}: catalogue prices in {', '.join(sorted(other))}, "
                                      f"the rate is in {lease['currency']} — no conversion made."))
    if llp_src == "catalog":
        if not llp["total"]:
            issues.append(("WARNING", f"Lease {lid} LLP {uid}: no LLPs with a catalogue price and limit — "
                                      "no LLP rate."))
            return []
        prm = dict(p0)
        if str(p0.get("llp_escalation") or "catalog").lower() == "catalog":
            # escalation follows the catalogue: the % of each later year = change of the total rate;
            # after the last catalogue year the default Escalation % applies
            sched = dict(prm.get("escalation_schedule") or {})
            prev = llp["total"]
            for y in range(y0 + 1, max(llp["years"] or [y0]) + 1):
                tot = tech.llp_rate(raw_parts, p0.get("stub_pct"), y)["total"]
                sched[str(y)] = round((tot / prev - 1) * 100, 6) if prev else 0.0
                prev = tot
            prm["escalation_schedule"] = sched
        cat_esc = str(p0.get("llp_escalation") or "catalog").lower() == "catalog"
        # catalogue prices are calendar-year lists: the rate steps once a year, on 1 January
        step = {"esc_freq": "Annual", "esc_date": pd.Timestamp(y0 + 1, 1, 1)} if cat_esc else {}
        levs = [{**v, "method": "FLAT", "rate": llp["total"], "rate_table_id": None, "params": prm, **step} for v in levs]
        lev0 = levs[0]
    llp_w = {str(x["sn"]): x["weight"] for x in (llp["parts"] if llp else [])}
    llp_claimed: dict[str, float] = {}

    # ── 1. start point ──
    obs = [o for o in _rows_for([o for o in fm.opening_balances if o["lease_id"] == lid
                                 and o["event_id"] == eid], lev_unit, uid, n_units)]
    ok_obs = []
    for o in obs:
        if o["currency"] and o["currency"] != lease["currency"]:
            continue                                   # C11 (consistency) — excluded
        if o["as_of"] > ctx.as_of:
            issues.append(("WARNING", f"MR_Opening_Balances {key} {o['as_of']:%Y-%m-%d}: after As_Of_Date — "
                                      "ignored."))
            continue
        ok_obs.append(o)
    ob = max(ok_obs, key=lambda o: o["as_of"]) if ok_obs else None
    legacy = _f((lev0["params"] or {}).get("opening_balance"))
    start_date, start_month, B = None, None, None
    if ob is not None:
        B = ob["as_of"]
        opening = float(ob["balance"])
        start_date = B + pd.Timedelta(days=1)
        if start_date < lease["delivery"]:
            issues.append(("INFO", f"MR_Opening_Balances {key}: dated before delivery — balance stands at "
                                   "delivery."))
            start_date = lease["delivery"]
    elif legacy is not None:
        opening, start_month = legacy, ctx.as_of_month
    else:
        opening = 0.0

    # ── 2. ledger scope ──
    led_all = _rows_for([g for g in fm.ledger if g["lease_id"] == lid and g["event_id"] == eid],
                        lev_unit, uid, n_units)
    ledger: dict[pd.Timestamp, list[dict]] = {}
    before = after = 0
    for g in led_all:
        if g["currency"] and g["currency"] != lease["currency"]:
            continue                                   # C11 — excluded
        if B is not None and g["date"] <= B:
            before += 1
            continue
        if _ms(g["date"]) > ctx.as_of_month and g["type"] != "CLAIM":     # a claim entered ahead is kept
            after += 1
            continue
        ledger.setdefault(_ms(g["date"]), []).append(g)
    if before:
        issues.append(("INFO", f"Lease {lid} {eid} {uid}: {before} MR_Ledger row(s) on/before the opening "
                               "balance date ignored (already in the balance)."))
    if after:
        issues.append(("WARNING", f"Lease {lid} {eid} {uid}: {after} MR_Ledger row(s) after the As_Of month "
                                  "ignored."))
    # the ledger replaces computed accruals in history only when it carries accruals (a claim
    # entered on its own does not)
    has_ledger = any(g["type"] in ("ACCRUAL", "PAYMENT", "ADJUSTMENT") for gs in ledger.values() for g in gs)
    claim_refs = {g["reference"] for g in led_all if g["type"] == "CLAIM" and g["reference"]}

    # ── 3. computed slices, per governing Lease_Events row ──
    slices = _slices(lease, periods, levs, start_date)
    if start_month is not None:
        slices = [s for s in slices if s["month"] >= start_month]
    rows: list[dict] = []
    adj_by_month: dict[pd.Timestamp, list[dict]] = {}
    for v in levs:
        mine = [s for s in slices if s["lev"] is v]
        if not mine:
            continue
        rate_fn, low = _rate_fn(v, fm)
        rv = _month_rows(v, lease, uid, ctx, low, issues, slices=mine)
        if not rv:
            continue
        rh_rows = _rh_rows(fm, lease, eid, v["unit_id"], uid)
        adj = base.get(v["adjustment_method"]) if v["adjustment_method"] else None
        actx = None
        if adj is not None:
            def prior(mm, _uid=uid):
                u = ctx.util(_uid, mm)
                if u is None:
                    return None
                return {"fh": u[0], "fc": u[1], "derate": ctx.derate(_uid, mm), "source": u[2]}
            actx = {"months": rv, "prior": prior, "rate_fn": rate_fn,
                    "adjustment_date": v["adjustment_date"], "params": v["params"],
                    "line": {k: x for k, x in _line(lease, uid, eid).items()
                             if k in ("lease_id", "asset_id", "unit_id", "event_id", "currency")}}
            prov = adj.provisional(actx) if hasattr(adj, "provisional") else [None] * len(rv)
        else:
            prov = [None] * len(rv)
        for r, p in zip(rv, prov):
            rh = _rh_at(rh_rows, r["d"], r["period_no"], v, lease, ctx) if rh_rows else None
            rate = _rh_rate(rh, v, fm, lease, r["ratio"], r["derate"], r["d"], low) if rh else None
            if rate is not None:
                r["accrued_rate"], r["rh"] = rate, rh
            else:
                b = p if p is not None else rate_fn(r["ratio"], r["derate"])
                r["base_rate"] = b
                r["accrued_rate"] = b * r["factor"]
            r["billed_rate"] = r["accrued_rate"]
            r["lev"], r["adj"] = v, adj
        if adj is not None:
            for ln in adj.compute(actx):
                adj_by_month.setdefault(ln["month"], []).append(ln)
        rows += rv
    rows.sort(key=lambda r: (r["month"], r["d"]))
    if not rows and not ledger and ob is None:
        return []
    comp: dict[pd.Timestamp, list[dict]] = {}
    for r in rows:
        comp.setdefault(r["month"], []).append(r)

    # shop visits: projected (future) + Event_History (history) of this unit/event
    pool = covers(lev0)
    pool_ev = _pool_visits(ctx, lease, uid, pool) if pool else {}
    sv = set(pool_ev) if pool else (_sv_months(ctx.proj, uid, eid) | ctx.history_visits(uid, eid))
    # special provision: the lessor brings a replacement engine instead of a shop visit → a
    # projected shop visit of that engine gives no claim (MR keeps accruing, the reserve builds)
    if ctx.provisions is not None:
        from fleet_erp.financial import provisions as _pv
        for m in sorted(sv):
            r = _pv.is_replaced(ctx.provisions, lease, uid, m) if m > ctx.as_of_month else None
            if r is not None:
                sv.discard(m)
                ctx.issues.append(("INFO", f"Lease {lease['lease_id']}: {eid} shop visit of {uid} ({m:%Y-%m}) not "
                                           f"claimed — engine replaced by the lessor (provision {r['provision_id']}); "
                                           "MR keeps accruing."))
    # a shop visit that starts inside the lease but finishes after redelivery: claimed at redelivery
    rd = _ms(lease["redelivery"])
    evp = getattr(ctx.proj, "events", None)
    if not pool and evp is not None and not evp.empty and "Unit_ID" in evp.columns:
        sel = evp[evp["Unit_ID"].astype(str) == str(uid)]
        ids = sel["Event_ID"].astype(str)
        sel = sel[ids.str.startswith("LLP_")] if eid.upper() == "LLP" else sel[ids == eid]
        for _, r in sel.iterrows():
            if _ms(r.get("Date")) <= rd < _done(r):
                sv.discard(_done(r))
                sv.add(rd)
    to_reserve = (lev0["params"] or {}).get("adj_to_reserve", True) not in (False, "false", "False", 0, "no", "No")

    out: list[dict] = []
    bal = opening
    contributed = False
    if ob is not None:
        out.append(_line(lease, uid, eid, month=_ms(B), type="MR_BALANCE", amount=r2(bal),
                         balance_after=r2(bal), tag="actual", source="HISTORICAL",
                         period_no=_period_at(periods, max(B, lease["delivery"])),
                         note=f"opening balance as of {B:%Y-%m-%d} (MR_Opening_Balances)"))

    for m in sorted(set(comp) | set(ledger)):
        hist = m <= ctx.as_of_month
        g_rows = ledger.get(m, [])
        sl = comp.get(m, [])
        pno = sl[-1]["period_no"] if sl else _period_at(periods, max(m, lease["delivery"]))
        tag_m = "actual" if g_rows else ("computed" if hist else "projected")

        def led_line(g, t, amt, bal_after, extra=""):
            return _line(lease, uid, eid, month=m, type=t, amount=r2(amt), balance_after=r2(bal_after),
                         tag="actual", source="HISTORICAL", period_no=pno,
                         currency=g["currency"] or lease["currency"],
                         note="; ".join(x for x in (f"MR_Ledger {g['type'].capitalize()}", g["reference"],
                                                    extra, g["notes"]) if x))

        # accrual
        acc = [g for g in g_rows if g["type"] == "ACCRUAL"]
        if acc:
            for g in acc:
                bal += float(g["amount"])
                if g["amount"] < 0:
                    issues.append(("WARNING", f"MR_Ledger {key} {g['reference']}: negative Accrual "
                                              "(credit note)."))
                out.append(led_line(g, "MR_ACCRUAL", g["amount"], bal))
        else:
            if hist and has_ledger:
                issues.append(("WARNING", f"Lease {lid} {eid} {uid}: ledger gap {m:%Y-%m} — computed accrual "
                                          "used."))
            for r in sl:
                v, rh = r["lev"], r.get("rh")
                amt = r2(r["accrued_rate"] * r["units"])
                bal += amt
                out.append(_line(lease, uid, eid, month=m, type="MR_ACCRUAL", amount=amt,
                                 units=r["units"], rate=r["accrued_rate"], ratio=r["ratio"],
                                 derate=r["derate"], source=r["source"], period_no=r["period_no"],
                                 balance_after=r2(bal),
                                 note="; ".join(x for x in (
                                     f"{v['method']} per {v['basis']}"
                                     + (" (provisional)" if r["adj"] is not None else ""),
                                     (f"Rate_History {rh['effective_from']:%Y-%m-%d}"
                                      + (f" {rh['reason']}" if rh["reason"] else "")) if rh else "",
                                     "part month" if r["frac"] < 1 else "",
                                     r["note"]) if x)))
        # adjustment
        adj_l = [g for g in g_rows if g["type"] == "ADJUSTMENT"]
        for g in adj_l:
            bal += float(g["amount"])
            out.append(led_line(g, "ADJ_DEBIT" if g["amount"] >= 0 else "ADJ_CREDIT", g["amount"], bal))
        comp_adj = adj_by_month.pop(m, [])
        if comp_adj and adj_l:
            issues.append(("INFO", f"Lease {lid} {eid} {uid}: computed adjustment {m:%Y-%m} replaced by the "
                                   "MR_Ledger Adjustment."))
        elif comp_adj:
            for ln in comp_adj:
                if to_reserve:
                    bal += ln["amount"]
                out.append({**{c: None for c in LINE_COLUMNS}, **ln, "period_no": pno,
                            "balance_after": r2(bal)})
        # claims / reimbursements / payments (ledger)
        for g in g_rows:
            t = g["type"]
            if t == "CLAIM" or (t == "REIMBURSEMENT" and g["reference"] not in claim_refs):
                if t == "REIMBURSEMENT":
                    issues.append(("INFO", f"MR_Ledger {key} {g['reference']}: Reimbursement without a matching "
                                           "Claim — treated as Claim + Reimbursement."))
                bal -= abs(float(g["amount"]))
                out.append(led_line(g, "MR_CLAIM", -abs(float(g["amount"])), bal))
                if bal < -0.005:
                    _flag(ctx, "C10", "warning", "MR_Ledger", f"{key}|{g['date']:%Y-%m-%d}|{g['reference']}",
                          "Amount", float(g["amount"]), r2(bal + abs(float(g["amount"]))),
                          f"MR_Ledger {key} {g['reference']}: claim {abs(float(g['amount'])):,.2f} exceeds the "
                          f"reserve balance — balance {r2(bal):,.2f}.")
            if t == "REIMBURSEMENT" and g["reference"] in claim_refs:
                out.append(led_line(g, "MR_REIMBURSEMENT", -abs(float(g["amount"])), bal,
                                    "matches claim — cash only"))
            if t == "PAYMENT":
                out.append(led_line(g, "MR_PAYMENT", g["amount"], bal, "cash only"))
        # computed claim at a shop visit (docs/finance/mr_accrual_and_claims.md — reimbursement basis,
        # lessor contribution)
        if m in sv and not (hist and has_ledger) and sl and not any(g["type"] in ("CLAIM", "REIMBURSEMENT") for g in g_rows):
            v = sl[-1]["lev"]
            p = v["params"] or {}
            src = sl[-1]["source"]
            lesser = str(p.get("reimbursement") or "full").lower() == "lesser_of_cost"
            if pool:
                hc = [ctx.history_cost(u, e, m) for e in pool_ev.get(m, ()) for u in {uid, *ctx.units_on(lease["asset_id"])}]
                hc = [c for c in hc if c is not None]
                cost = sum(hc) if hist and hc else None
            else:
                cost = ctx.history_cost(uid, eid, m) if hist else None
            cost_src = "actual cost (Event_History)" if cost is not None else ""
            if cost is None and _num(p.get("event_cost")) is not None:
                cpct = _num(p.get("event_cost_escalation_pct"))
                cost = escalate(float(_num(p.get("event_cost"))), _date_or(p.get("event_cost_date"), v["rate_start"] or lease["delivery"]),
                                None, v["esc_pct"] if cpct is None else cpct, m, "Annual")
                cost_src = "estimated event cost"
            if cost is None:                                 # then the Event_Costs table
                tc = _table_cost(ctx, lease, uid, pool_ev.get(m, ()) if pool else (eid,), m, bool(pool))
                if tc is not None:
                    cost, ccur = tc
                    cost_src = "event cost (Event_Costs)"
                    if ccur and ccur != str(lease["currency"] or "").upper():
                        issues.append(("WARNING", f"Lease {lid} {eid} {uid}: Event_Costs cost in {ccur}, the reserve "
                                                  f"is in {lease['currency']} — no conversion made."))
            left = cost
            lc = _num(p.get("lessor_contribution"))
            if lc and not contributed:
                esc = str(p.get("lessor_contribution_escalated", True)).lower() not in ("false", "0", "no", "fixed")
                amt = lc * (_factor(v, lease, m) if esc else 1.0)
                if cost is not None:
                    amt = min(amt, cost)
                    left = cost - amt
                contributed = True
                out.append(_line(lease, uid, eid, month=m, type="LESSOR_CONTRIBUTION", amount=r2(-amt), source=src,
                                 period_no=pno, balance_after=r2(bal),
                                 note="lessor contribution at first shop visit" + (" (escalated)" if esc else " (fixed)")
                                 + (f"; {cost_src} {r2(cost):.2f}" if cost is not None else "")))
            if llp_use and v["reimbursable"]:
                room = bal if v["cap"] is None else min(bal, v["cap"])
                for rp in ctx.llp_replacements(uid, m, hist, rd):
                    sn = rp["event_id"][4:]
                    cost = rp["cost"]
                    if cost is None:
                        pr = next((x["price"] for x in (llp["parts"] if llp else []) if str(x["sn"]) == sn), None)
                        cost = pr
                    if cost is None:
                        issues.append(("WARNING", f"Lease {lid} LLP {uid}: no cost for {rp['name']} ({m:%Y-%m}) — not claimed."))
                        continue
                    if not rp["actual"]:
                        part = next((x for x in ctx.llp_parts().get(uid, []) if str(x["sn"]) == sn), None)
                        if part and part.get("prices"):              # catalogue price of that year; after the last year + Escalation %
                            from fleet_erp.technical import engine as tech
                            pr, _y = tech.price_in(part["prices"], m.year)
                            cost = pr * (1 + (v["esc_pct"] or 0) / 100) ** max(0, m.year - max(part["prices"]))
                        else:
                            cost = cost * _factor(v, lease, m)       # catalogue price, escalated like the rate
                    w = llp_w.get(sn)
                    if llp_use == "per_llp" and w is not None:
                        share = max(w * (bal + sum(llp_claimed.values())) - llp_claimed.get(sn, 0.0), 0.0)
                        claim = min(cost, share, room, max(bal, 0.0))
                        why = f"its own share {r2(share):,.2f}"
                    else:
                        claim = min(cost, room, max(bal, 0.0))
                        why = f"engine LLP reserve {r2(bal):,.2f}"
                    if claim <= 0:
                        continue
                    bal -= claim
                    room -= claim
                    llp_claimed[sn] = llp_claimed.get(sn, 0.0) + claim
                    out.append(_line(lease, uid, eid, month=m, type="MR_CLAIM", amount=r2(-claim),
                                     source=src, period_no=pno, balance_after=r2(bal),
                                     note=f"claim at replacement of {rp['name']}"
                                          + (" (Event_History)" if hist else " (projected)")
                                          + f"; cost {r2(cost):,.2f}, from {why}"))
            elif v["reimbursable"] and bal > 0:
                claim = bal if v["cap"] is None else min(bal, v["cap"])
                why = ""
                if lesser:
                    if left is None:
                        issues.append(("WARNING", f"Lease {lid} {eid} {uid}: reimbursement is the lesser of the event "
                                                  "cost and the reserve, but no event cost is known — full balance used."))
                    else:
                        claim = min(claim, max(left, 0.0))
                        why = f"lesser of {cost_src} {r2(left):.2f}" + (" (after lessor contribution)" if left != cost else "") \
                              + f" and reserve {r2(bal):.2f}"
                if lesser and left is not None:
                    bal -= claim                                     # the rest stays in the reserve
                    tail_note = f"; {r2(bal):.2f} stays in the reserve" if bal > 0 else ""
                else:
                    tail_note = f"; {r2(bal - claim):.2f} above cap forfeited" if claim < bal else ""
                    bal = 0.0
                out.append(_line(lease, uid, eid, month=m, type="MR_CLAIM", amount=r2(-claim),
                                 source=src, period_no=pno, balance_after=r2(bal),
                                 note="; ".join(x for x in (
                                     "claim at shop visit" + (f" of {', '.join(sorted(pool_ev.get(m, ())))}" if pool else "")
                                     + (" (Event_History)" if hist else " (projected)"), why) if x)
                                 + tail_note))
        out.append(_line(lease, uid, eid, month=m, type="MR_BALANCE", amount=r2(bal),
                         source=sl[-1]["source"] if sl else "HISTORICAL", period_no=pno,
                         balance_after=r2(bal), tag=tag_m, note="end-of-month reserve balance"))
    for m, lns in sorted(adj_by_month.items()):      # posting month had no accrual row
        for ln in lns:
            out.append({**{c: None for c in LINE_COLUMNS}, **ln,
                        "period_no": _period_at(periods, max(m, lease["delivery"]))})
    if out and out[-1]["type"] == "MR_BALANCE" and out[-1]["month"] == _ms(lease["redelivery"]):
        out[-1]["note"] = "end-of-lease balance — retained by lessor"
    return out


def _eol_lines(lev, lease, uid, ctx, issues) -> list[dict]:
    if lev.get("currency"):
        lease = {**lease, "currency": lev["currency"]}
    eid = lev["event_id"]
    proj = ctx.proj
    if eid.upper() == "LLP":
        issues.append(("INFO", f"Lease {lease['lease_id']}: EOL on LLPs is not supported in phase 1."))
        return []
    if lease["redelivery"] < ctx.as_of:
        return []
    series = None
    for s in (getattr(proj, "unit_series", None) or []):
        if s.get("unit_id") == uid and str(s.get("event_id")) == eid:
            series = s
            break
    if series is None or not getattr(proj, "dates", None):
        issues.append(("WARNING", f"Lease {lease['lease_id']} EOL {eid} {uid}: no projected "
                                  "condition for this unit/event — EOL not computed."))
        return []
    drv = str(series.get("driver") or "").upper()
    from fleet_erp.technical.engine import is_apuh
    want = ("MONTH" if drv.startswith("CALENDAR") else "APU_HR" if is_apuh(drv)
            else "FH" if drv == "FH" else "FC")
    if lev["basis"] != want and not ({lev["basis"], want} <= {"APU_HR", "FH"}):
        issues.append(("ERROR", f"Lease {lease['lease_id']} EOL {eid} {uid}: Basis {lev['basis']} "
                                f"does not match the event's driver ({drv or '?'}) — EOL not computed."))
        return []
    dates = [pd.Timestamp(d) for d in proj.dates]
    rme = (lease["redelivery"] + pd.offsets.MonthEnd(0)).normalize()
    if rme > dates[-1]:
        issues.append(("WARNING", f"Lease {lease['lease_id']} EOL {eid} {uid}: redelivery beyond "
                                  "the projection horizon — EOL not computed."))
        return []
    i = int(np.searchsorted([d.value for d in dates], rme.value, side="right")) - 1
    i = max(i, 0)
    used_at_return = float(series["series"][i])
    delta = used_at_return - (lev["delivery_condition"] or 0.0)

    # rate period: max(delivery, last SV of this event inside the lease) → redelivery
    rate_fn, low = _rate_fn(lev, ctx.fm)
    svs = [d for d in _sv_months(proj, uid, eid)
           if _ms(lease["delivery"]) <= d <= _ms(lease["redelivery"])]
    start = max(svs) if svs else None
    rows = _month_rows(lev, lease, uid, ctx, low, [], start=start)
    fh = sum(r["fh"] for r in rows)
    fc = sum(r["fc"] for r in rows)
    ders = [r["derate"] for r in rows if r["derate"] is not None]
    ratio = fh / fc if fc > 0 else low
    derate = float(np.mean(ders)) if ders else ctx.derate(uid, _ms(lease["redelivery"]))
    rate = rate_fn(ratio, derate) * _factor(lev, lease, lease["redelivery"])
    periods = _periods(lease, ctx)
    rh = _rh_at(_rh_rows(ctx.fm, lease, eid, lev["unit_id"], uid), lease["redelivery"],
                _period_at(periods, lease["redelivery"]), lev, lease, ctx)
    if rh is not None:
        r_rh = _rh_rate(rh, lev, ctx.fm, lease, ratio, derate, lease["redelivery"], low)
        if r_rh is not None:
            rate = r_rh
    comp = delta * rate
    if lev["eol_direction"] == "ONE_WAY":
        comp = max(comp, 0.0)
    return [_line(lease, uid, eid, month=_ms(lease["redelivery"]), type="EOL_COMP",
                  amount=r2(comp), units=delta, rate=rate, ratio=ratio, derate=derate,
                  source="PROJECTED", tag="projected",
                  period_no=_period_at(periods, lease["redelivery"]),
                  note=(f"{lev['eol_direction']}: used {used_at_return:.1f} {want} at return − "
                        f"delivery condition {lev['delivery_condition'] or 0:.1f}"))]


# ─────────────────────────────────────────────────────────────
# Orchestration
# ─────────────────────────────────────────────────────────────

def run_full(ds, proj, use_ledger: bool = True) -> FinanceResult:
    """Model + lines + issues. Never raises. ``use_ledger=False`` ignores MR_Ledger actuals
    (computed values only — what invoices are reconciled against)."""
    fm = load_model(ds)
    if not use_ledger:
        fm.ledger = []
    issues = list(fm.issues)
    if not fm.active:
        return FinanceResult(fm, empty_lines(), issues)
    try:
        ctx = _Ctx(ds, proj, fm)
        out: list[dict] = []
        for lease in fm.leases:
            if lease["owned"]:
                issues.append(("INFO", f"Lease {lease['lease_id']}: owned asset — no rent/MR/EOL."))
                continue
            if lease.get("invalid_periods"):
                issues.append(("ERROR", f"Lease {lease['lease_id']}: Lease_Periods invalid "
                                        f"({lease['invalid_periods']}) — no cash flows for this lease."))
                continue
            rent = _rent_lines(lease, ctx)
            out += rent
            out += _rent_reduction_lines(lease, ctx, rent)
            new_asset = lease["asset_id"] not in ctx.known
            if new_asset:
                issues.append(("INFO", f"Lease {lease['lease_id']}: {lease['asset_id']} is not in the fleet "
                                       "database (contract-only) — rent and MONTH-basis MR only; "
                                       "no utilisation, shop-visit claims or EOL."))
            # rows of one (event, unit, payment type) that differ by Period_No share one
            # reserve; rows repeating the same Period_No stay separate (as before periods).
            groups: list[tuple[tuple, list[dict]]] = []
            for e in fm.lease_events:
                if e["lease_id"] != lease["lease_id"]:
                    continue
                k = (e["event_id"], e["unit_id"], e["payment_type"])
                for gk, g in groups:
                    if gk == k and e["period_no"] not in {x["period_no"] for x in g}:
                        g.append(e)
                        break
                else:
                    groups.append((k, [e]))
            periods = _periods(lease, ctx)
            for _k, levs in groups:
                lev = levs[0]
                if new_asset or (lev["unit_id"] and lev["unit_id"] not in ctx.known):
                    if lev["payment_type"] == "MR" and all(v["basis"] == "MONTH" for v in levs):
                        out += _mr_lines(levs, lease, lev["unit_id"] or lease["asset_id"], ctx, issues)
                    else:
                        issues.append(("INFO", f"Lease {lease['lease_id']} {lev['event_id']}: "
                                               f"{lev['payment_type']} on {lev['basis']} skipped — no "
                                               "projection for a contract-only asset."))
                    continue
                try:
                    units = _units_for(lev, lease, proj, issues, ctx)
                    if not lev["unit_id"]:
                        # an engine with its own rate for this event (Unit_ID set) uses that rate only
                        own = {k[1] for k, _g in groups if k[0] == lev["event_id"] and k[2] == lev["payment_type"] and k[1]}
                        skip = [u for u in units if u in own]
                        if skip:
                            units = [u for u in units if u not in own]
                            ctx.issues.append(("INFO", f"Lease {lease['lease_id']} {lev['event_id']}: {', '.join(skip)} "
                                                       "has its own rate — the all-engines rate does not apply to it."))
                    for uid in units:
                        if lev["payment_type"] == "MR":
                            out += _mr_lines(levs, lease, uid, ctx, issues, n_units=len(units))
                        else:
                            v = _variant(levs, _period_at(periods, lease["redelivery"]))
                            if v is not None:
                                out += _eol_lines(v, lease, uid, ctx, issues)
                except Exception as exc:
                    issues.append(("ERROR", f"Lease {lease['lease_id']} {lev['event_id']}: {exc}"))
        issues += ctx.issues
        flags = ctx.flags
        df = pd.DataFrame(out, columns=LINE_COLUMNS) if out else empty_lines()
        if not df.empty:
            later = df["month"] > ctx.as_of_month
            df["tag"] = df["tag"].where(df["tag"].notna(), np.where(later, "projected", "computed"))
            df["line_type"] = df["type"].map(LINE_TYPE).fillna("Other")
            df["period_no"] = df["period_no"].astype(object)
            df["_o"] = df["type"].map(_TYPE_ORDER).fillna(9)
            df = (df.sort_values(["lease_id", "month", "unit_id", "event_id", "_o"],
                                 na_position="first", kind="stable")
                  .drop(columns="_o").reset_index(drop=True))
        return FinanceResult(fm, df, issues, flags)
    except Exception as exc:
        issues.append(("ERROR", f"Finance engine failed: {exc}"))
        return FinanceResult(fm, empty_lines(), issues)


def _rent_reduction_lines(lease, ctx, rent) -> list[dict]:
    """Special provision RENT_REDUCTION (financial/provisions.py): negative rent while a spare
    engine / APU of the lessee is installed on the aircraft, prorated by days."""
    from fleet_erp.financial import provisions as pv
    if ctx.provisions is None:
        return []
    by_month: dict = {}
    for r in rent:
        by_month[r["month"]] = r["rate"]
    out = []
    periods = _periods(lease, ctx)
    for seg in pv.segments(ctx.provisions, lease):
        lines = pv.reduction_lines(seg, by_month, lease["redelivery"], lease["currency"])
        if seg["settlement"] == "end_of_lease" and lines:
            # built up month by month, settled once in the redelivery month
            m = _ms(lease["redelivery"])
            total = r2(sum(ln["amount"] for ln in lines))
            out.append(_line(lease, seg["unit_id"], None, month=m, type="RENT_REDUCTION", amount=total,
                             units=r2(sum(ln["units"] for ln in lines)), rate=lines[-1]["rate"],
                             period_no=_month_period(lease, periods, m),
                             source="HISTORICAL" if m <= ctx.as_of_month else "PROJECTED",
                             note=f"rent reduction settled at end of lease: spare {seg['unit_id']} on "
                                  f"{seg['position'] or 'wing'} {lines[0]['month']:%Y-%m} → {lines[-1]['month']:%Y-%m}"))
            continue
        for ln in lines:
            m = ln["month"]
            out.append(_line(lease, seg["unit_id"], None, month=m, type="RENT_REDUCTION", amount=ln["amount"],
                             units=ln["units"], rate=ln["rate"],
                             period_no=_month_period(lease, periods, m),
                             source="HISTORICAL" if m <= ctx.as_of_month else "PROJECTED", note=ln["note"]))
    return out


def run(ds, proj) -> pd.DataFrame:
    """Monthly cash-flow lines (LINE_COLUMNS). Empty when no finance sheets."""
    return run_full(ds, proj).lines


def reminders(fm: FinanceModel, start, days: int = 90) -> list[dict]:
    """Upcoming escalation / adjustment / period-end / redelivery dates in [start, start + days].

    Rent escalations per lease period and MR rate escalations follow Escalation_Frequency
    (Annual default). Kinds: RENT_ESCALATION, RATE_ESCALATION, ADJUSTMENT, PERIOD_END,
    REDELIVERY."""
    start = pd.Timestamp(start).normalize()
    end = start + pd.Timedelta(days=int(days))
    out = []

    def add(d, kind, lease, eid=None, note="", period_no=None):
        out.append({"date": d.strftime("%Y-%m-%d"), "kind": kind, "lease_id": lease["lease_id"],
                    "asset_id": lease["asset_id"], "event_id": eid, "note": note, "period_no": period_no})

    def stepped(first, freq, base_start, kind, lease, eid=None, note="", lo=None, hi=None, period_no=None):
        step = frequency_months(freq)
        if step is None:
            return
        if first is None:
            if base_start is None:
                return
            first = base_start + pd.DateOffset(months=step or 12)
        hi = min(hi or lease["redelivery"], lease["redelivery"], end)
        for d in escalation_dates(first, freq, hi):
            if d >= start and (lo is None or d > lo):
                add(d, kind, lease, eid, note, period_no)

    by_id = {l["lease_id"]: l for l in fm.leases}
    for lease in fm.leases:
        if lease["owned"]:
            continue
        pers = fm.periods.get(lease["lease_id"]) or [{
            "period_no": 1, "start": lease["delivery"], "end": lease["redelivery"],
            "esc_pct": lease["rent_esc_pct"], "esc_date": lease["rent_esc_date"],
            "esc_freq": lease.get("rent_esc_freq"), "implicit": True}]
        for p in pers:
            if p.get("esc_pct"):
                base_start = lease["delivery"] if p.get("implicit") else p["start"]
                stepped(p["esc_date"], p.get("esc_freq"), base_start, "RENT_ESCALATION", lease,
                        note=f"rent +{p['esc_pct']}% ({p.get('esc_freq') or 'Annual'})",
                        lo=base_start, hi=p["end"], period_no=p["period_no"])
            if not p.get("implicit") and p["end"] < lease["redelivery"] and start <= p["end"] <= end:
                add(p["end"], "PERIOD_END", lease, note=f"Period {p['period_no']} ends", period_no=p["period_no"])
        if start <= lease["redelivery"] <= end:
            add(lease["redelivery"], "REDELIVERY", lease, note="lease redelivery")
    for lev in fm.lease_events:
        lease = by_id.get(lev["lease_id"])
        if lease is None or lease["owned"]:
            continue
        lo, hi = lev["rate_start"] or lease["delivery"], None
        if lev.get("period_no") is not None:
            p = next((x for x in fm.periods.get(lease["lease_id"], []) if x["period_no"] == lev["period_no"]), None)
            if p is not None:
                hi = p["end"]
        if lev["esc_pct"]:
            stepped(lev["esc_date"], lev.get("esc_freq"), lo, "RATE_ESCALATION", lease, lev["event_id"],
                    f"{lev['payment_type']} rate +{lev['esc_pct']}% ({lev.get('esc_freq') or 'Annual'})",
                    lo=lo, hi=hi, period_no=lev.get("period_no"))
        if lev["adjustment_method"]:
            stepped(lev["adjustment_date"], "Annual", None, "ADJUSTMENT", lease, lev["event_id"],
                    lev["adjustment_method"], hi=hi, period_no=lev.get("period_no"))
    return sorted(out, key=lambda r: (r["date"], r["lease_id"], r["kind"]))
