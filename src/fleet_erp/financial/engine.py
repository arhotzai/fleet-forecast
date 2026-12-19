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
      Utilization row inherits its tail's) → PROJECTED. No projected utilisation for the unit / its
      aircraft (no Utilization row, or beyond the horizon): the average of the last 12 months of actual
      utilisation (note "projected from the average of the last 12 months…"), so MR paid runs to
      redelivery for every rate — also without a current status (status gates shop visits / claims only).
    - opts ``estimate_missing`` (with ``strict_history``): a month up to the status month after the last
      month entered for the unit / its aircraft is estimated from the projected utilisation (else the
      12-month average), flag ``estimated``, note "Estimate · no utilisation entered"; holes before the
      last entered month and units with nothing entered stay at 0 (flag ``no_utilisation``).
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
* APU_HR basis = the APU's running hours (``_Ctx.apu_hours``): past months its own
  Historic_Utilization row as reported, or the tail's FH × Params ``apu_hr_per_fh`` (else the
  Utilization hours per FH of the APU / the tail, else 1.0); later months the technical
  projection's APU hours (Annual_APU_Hours / APU_Hours_Per_FH, the tail's when inherited — the
  same hours its shop visits are projected on).
* Shop share: an inherited (tail) or projected month of a unit in the shop is reduced by the share
  of the month it was off — recorded visits (Event_History + TAT) up to the status month, the
  projection's visits after it. A unit's own Historic_Utilization row is taken as reported.
* A FLAT rate or an APU_HR rate gets no per-month "ratio undefined" note (one INFO issue for an
  APU_HR reserve instead).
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
* MR_Opening_Balances (docs/finance/specs/cashflow_by_asset.md §7): EVERY row resets the running
  balance at the close of its date — also rows dated after Config As_Of_Date. The reserve is
  computed from its start; the month containing the date shows MR_BALANCE (Tag actual, flag
  ``balance_entered``, note "entered X; computed Y; difference"). A date inside a month: the
  month's MR_ACCRUAL keeps its full amount, only the share of the month after the date is added
  to the balance. A row dated before delivery stands at delivery.
* MR_Ledger (§8): replaces the computed line of ITS month and reserve only (any month, also after
  As_Of): Accrual → MR_ACCRUAL (our quantity / rate kept, ``estimate_amount`` when different);
  Payment → informational MR_PAYMENT; Claim / Reimbursement → MR_CLAIM (−|amount|); Adjustment →
  ADJ_DEBIT / ADJ_CREDIT. Computed claims at recorded / projected shop visits stay unless the
  ledger holds a claim for that visit (no double claim).
* Shop visits (§5): one visit = the events of one unit with the same date (projection) or the
  same Event_Date (Event_History, dated ≤ end of the As_Of month). Return = start + the longest
  TAT of the visit; the claim falls in the return month (or the redelivery month when the unit is
  back after redelivery). The visit cost (Event_History cost → the lease's event_cost escalated
  to the visit month → Event_Costs of the visit year) drives lesser-of claims.
* ``run_full(..., opts=…)`` options used by the per-asset cash flow (financial/cashflow_asset.py):
  ``strict_history`` (months ≤ As_Of without Historic_Utilization get no accrual, flag
  ``no_utilisation``, instead of the projected fallback), ``gap`` (GAP lines in the status month),
  ``projected_visits`` (False = Event_History visits only), ``require_status`` (no projected
  visit / claim for an event without current status), ``invoices`` (approved Invoice_Lines not yet
  in MR_Ledger are applied as ledger rows), ``detail`` (extra columns DETAIL_COLUMNS).
* Every line carries period_no, line_type (Rent / MR / EOL / Adjustment / Claim / Payment /
  Balance), balance_after (MR reserve after the line) and tag (actual / history /
  projected: months ≤ As_Of month are history, later months projected).
* MR_Ledger Transfer (a pair −X / +X, Reference CARRY-…) moves a balance between two reserves
  (MR_TRANSFER, no cash); Close paid / Close kept close a balance (BALANCE_CLOSED cash to the airline /
  BALANCE_KEPT no cash) — neither is MR paid nor a claim.

Plan 2026-12-18 step 1 (docs/finance/unit_replacement_and_payment_type.md):
* Leases.Record_From: nothing before it (rent, MR, ledger rows, claims, balances); a balance dated on
  or before it is the opening balance the reserve starts from.
* Lease_Events.Charge_From_Date / Rate_End_Date (+ Params ``paused``): a rate is charged only on those
  days (engine / APU replacement); the escalation still runs from Rate_Start_Date. A unit's flying in a
  month follows its Unit_Movements installation that month (else its current aircraft).
* Params ``type_change_date`` / ``type_change_to``: MR → EOL (MR stops the day before; EOL at
  redelivery for the utilisation since the change, unless a shop visit followed it) or EOL → MR (EOL
  settled on the change date, MR from it). Params ``eol_to_reserve``: the EOL payment is added to the
  rate's MR reserve on its date (claimable) instead of a one-off cash item; ``eol_paid_amount`` /
  ``eol_paid_date`` = the amount actually paid.
"""

from __future__ import annotations

import calendar
import re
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
# additive columns of a detailed run (opts detail): spec cashflow_by_asset §2.2
DETAIL_COLUMNS = ["flags", "in_shop_days", "visit_id", "estimate_amount", "cf_source", "quantity_unit",
                  # MR_CLAIM: what the claim was limited by (balance at return / induction, cost, cap)
                  "claim_basis"]
_TYPE_ORDER = {"RENT": 0, "RENT_REDUCTION": 0.5, "MR_ACCRUAL": 1, "GAP": 1.5, "ADJ_DEBIT": 2, "ADJ_CREDIT": 2, "ANNUAL_ADJUSTMENT": 2,
               "EVENT_COST": 2.5,
               "LESSOR_CONTRIBUTION": 2.9, "MR_CLAIM": 3, "MR_TRANSFER": 3.2, "BALANCE_CLOSED": 3.3, "BALANCE_KEPT": 3.3,
               "MR_REIMBURSEMENT": 3.5, "MR_PAYMENT": 3.5, "EOL_OFFSET": 3.8, "MR_RETAINED": 3.8, "MR_BALANCE": 4,
               "EOL_COMP": 5}
# lines that move a reserve but are no cash: a balance moved between reserves (MR_TRANSFER), a balance closed
# and kept by the lessor (BALANCE_KEPT), the MR balance kept at redelivery (MR_RETAINED). BALANCE_CLOSED (paid
# to the airline) and EOL_OFFSET (the MR balance set against the end-of-lease payment) are cash.
NON_CASH_TYPES = ("MR_TRANSFER", "BALANCE_KEPT", "MR_RETAINED", "MR_BALANCE")
# engine type → SCHEMA §5.5 / §7 Line_Type (what an invoice line is matched on)
LINE_TYPE = {"RENT": "Rent", "RENT_REDUCTION": "Rent", "MR_ACCRUAL": "MR", "MR_PAYMENT": "Payment", "MR_CLAIM": "Claim",
             "MR_REIMBURSEMENT": "Reimbursement", "LESSOR_CONTRIBUTION": "Contribution",
             "MR_BALANCE": "Balance", "ADJ_DEBIT": "Adjustment", "ADJ_CREDIT": "Adjustment",
             "ANNUAL_ADJUSTMENT": "Adjustment",
             "EOL_COMP": "EOL", "GAP": "MR", "EVENT_COST": "Event cost", "MR_TRANSFER": "Transfer",
             "BALANCE_CLOSED": "Balance closed", "BALANCE_KEPT": "Balance closed", "EOL_OFFSET": "EOL",
             "MR_RETAINED": "Balance"}
_QTY_UNIT = {"FH": "FH", "FC": "FC", "APU_HR": "APUH", "MONTH": "MONTH"}


def flag_difference(invoiced, estimate) -> bool:
    """Invoice difference flag (spec §9.3): |invoiced − estimate| > max(0.5 % of |estimate|, 1.00)."""
    d = round(abs(float(invoiced) - float(estimate)), 2)
    return d > round(max(0.005 * abs(float(estimate)), 1.00), 2)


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
    def __init__(self, ds, proj, fm: FinanceModel, opts: dict | None = None):
        from fleet_erp.technical import engine as tech
        self.fm = fm
        self.proj = proj
        self.ds = ds
        self.opts = dict(opts or {})
        self.strict = bool(self.opts.get("strict_history"))
        self.detail = bool(self.opts.get("detail"))
        self._visit_list = None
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
        self.status_end = (self.as_of + pd.offsets.MonthEnd(0)).normalize()   # end of the status month S
        # past shop visits (Event_History, Event_Date ≤ end of the As_Of month) → visits() / claims
        self._hist_rows: list[dict] = []
        try:
            from fleet_erp.consistency import event_history
            self._hist_rows = [e for e in event_history(ds) if e["date"] is not None and e["date"] <= self.status_end]
        except Exception:
            self._hist_rows = []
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

        # installations (Unit_Movements): the aircraft a unit flew with in a given month (engine / APU
        # replacement) — a month a movement covers uses that aircraft, any other month the current one
        self.moves: dict[str, list[tuple[str, pd.Timestamp, pd.Timestamp | None]]] = {}
        mv = ds.get("Unit_Movements")
        if mv is not None and not mv.empty and {"Unit_ID", "Tail", "Installed_Date"} <= set(mv.columns):
            for r in mv.to_dict("records"):
                u, t = r.get("Unit_ID"), r.get("Tail")
                on = pd.to_datetime(r.get("Installed_Date"), errors="coerce")
                off = pd.to_datetime(r.get("Removed_Date"), errors="coerce") if "Removed_Date" in mv.columns else pd.NaT
                if u is None or t is None or pd.isna(on) or (not isinstance(u, str) and pd.isna(u)) \
                        or (not isinstance(t, str) and pd.isna(t)) or not str(t).strip() or not str(u).strip():
                    continue
                self.moves.setdefault(str(u).strip(), []).append(
                    (str(t).strip(), pd.Timestamp(on).normalize(), None if pd.isna(off) else pd.Timestamp(off).normalize()))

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
        self.proj_apuh: dict[str, dict[pd.Timestamp, float]] = {}
        if proj is not None and getattr(proj, "dates", None):
            as_of_me = (self.as_of + pd.offsets.MonthEnd(0)).normalize()
            umap = tech._build_utilisation(ds, list(proj.dates), as_of_me)
            for uid, u in umap.items():
                self.proj_util[uid] = {_ms(dt): (float(fh), float(fc))
                                       for dt, fh, fc in zip(u.dates, u.fh, u.fc)}
                self.proj_apuh[uid] = {_ms(dt): float(h) for dt, h in zip(u.dates, u.apuh)}
        # APU hours per FH of a Utilization row (APU_Hours_Per_FH, else Annual_APU_Hours ÷ Annual_FH);
        # rows with an own APU figure (the technical projection then counts those hours, not FH)
        self.apu_ratio: dict[str, float] = {}
        self.apu_own: set[str] = set()
        if ut is not None and not ut.empty and "Unit_ID" in ut.columns:
            for rec in ut.to_dict("records"):
                u_ = str(rec.get("Unit_ID") or "").strip()
                k_, h_, f_ = _f(rec.get("APU_Hours_Per_FH")), _f(rec.get("Annual_APU_Hours")), _f(rec.get("Annual_FH"))
                if not u_:
                    continue
                if h_ is not None and h_ > 0:
                    self.apu_own.add(u_)
                    if f_ is not None and f_ > 0:
                        self.apu_ratio[u_] = h_ / f_
                elif k_ is not None and k_ > 0:
                    self.apu_own.add(u_)
                    self.apu_ratio[u_] = k_

        # historical utilisation
        self.hist: dict[str, dict[pd.Timestamp, tuple[float, float]]] = {}
        self.hist_counters: dict[str, dict[pd.Timestamp, dict]] = {}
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
                # counters read on the row (TSN / CSN at the end of that month) — Gap (spec §6)
                tsn, csn = _f(rec.get("TSN")), _f(rec.get("CSN"))
                if tsn is not None or csn is not None:
                    c = self.hist_counters.setdefault(str(uid).strip(), {}).setdefault(key, {})
                    if tsn is not None:
                        c["tsn"] = tsn
                    if csn is not None:
                        c["csn"] = csn

        self.known |= set(self.hist)          # actual utilisation also makes it computable
        if late:
            self.issues.append(("WARNING", f"Historic_Utilization: {late} row(s) after As_Of_Date "
                                           "ignored (the snapshot defines the cut)."))

        # derate fallbacks
        self._avg: dict = {}
        self.avg_used: set = set()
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

    def hist_off_share(self, uid: str, m: pd.Timestamp) -> float:
        """Share of a month up to the status month the unit spent in the shop: its own recorded visits
        (Event_History date + TAT, overlaps once)."""
        if not hasattr(self, "_hist_off"):
            self._hist_off = {}
            for v in self.visits():
                if v["source"] == "actual_visit" and v["return"] > v["start"]:
                    self._hist_off.setdefault(v["unit_id"], []).append((v["start"], v["return"]))
        iv = self._hist_off.get(uid)
        if not iv:
            return 0.0
        from fleet_erp.technical import engine as tech
        return tech.off_union(m, m + pd.offsets.MonthBegin(1), iv)

    def tail_at(self, uid: str, m: pd.Timestamp) -> str | None:
        """Aircraft the unit is installed on in month m: the installation (Unit_Movements) covering most
        days of the month, else the current one (Fleet / Components)."""
        mv = self.moves.get(uid)
        if mv:
            me = m + pd.offsets.MonthEnd(0)
            best, nbest = None, 0
            for t, on, off in mv:
                a, b = max(on, m), min(off if off is not None else me, me)
                n = (b - a).days + 1
                if n > nbest:
                    best, nbest = t, n
            if best is not None:
                return best
        return self.tail_of.get(uid)

    def util(self, uid: str, m: pd.Timestamp):
        """(fh, fc, source, inherited) for one unit/month, or None when no data. With
        ``strict_history`` a month ≤ As_Of uses Historic_Utilization only (no projected fallback).
        A unit without its own figures flies with the aircraft it is installed on; in a month it
        spent in the shop the inherited (or projected) flying is reduced by the shop share — past
        months by its recorded visits, later months by the projection's. A unit's own reported
        history is taken as reported."""
        tail = self.tail_at(uid, m)
        if m <= self.as_of_month:
            for k in (uid, tail):
                if k and m in self.hist.get(k, {}):
                    fh, fc = self.hist[k][m]
                    if k != uid:
                        off = self.hist_off_share(uid, m)
                        if off:
                            fh, fc = fh * (1 - off), fc * (1 - off)
                    return fh, fc, "HISTORICAL", k != uid
            if self.strict:
                return None
        for k in (uid, tail):
            if k and m in self.proj_util.get(k, {}):
                fh, fc = self.proj_util[k][m]
                off = self.off_share(uid, m) if m > self.as_of_month else self.hist_off_share(uid, m)
                if off:                                   # in the shop: no flying, no flight-based MR
                    fh, fc = fh * (1 - off), fc * (1 - off)
                if m <= self.as_of_month and self.hist and (uid, m) not in self._warned_missing:
                    self._warned_missing.add((uid, m))
                    self.issues.append(("WARNING", f"{uid}: missing history {m:%Y-%m} — projected "
                                                   "utilisation used."))
                return fh, fc, "PROJECTED", k != uid
        if m > self.as_of_month:
            # no projected utilisation (no Utilization row for the unit / aircraft, or beyond the projection):
            # the average of the last 12 months of actual utilisation, so MR paid runs to redelivery
            a = self.avg_util(uid, tail)
            if a is not None:
                fh, fc, k = a
                off = self.off_share(uid, m)
                if off:
                    fh, fc = fh * (1 - off), fc * (1 - off)
                self.avg_used.add((uid, m))
                return fh, fc, "PROJECTED", k != uid
        return None

    def avg_util(self, uid: str, tail: str | None = None):
        """(fh, fc, key) = monthly mean of the last 12 months of actual utilisation (Historic_Utilization up
        to the status month) of the unit, else of the aircraft it is on; None when there is none."""
        if not hasattr(self, "_avg"):
            self._avg = {}
            self.avg_used = set()
        tail = tail if tail is not None else self.tail_of.get(uid)
        for k in (uid, tail):
            if not k:
                continue
            if k not in self._avg:
                h = self.hist.get(k) or {}
                ms = sorted(x for x in h if x <= self.as_of_month)[-12:]
                self._avg[k] = (sum(h[x][0] for x in ms) / len(ms), sum(h[x][1] for x in ms) / len(ms)) if ms else None
            if self._avg[k] is not None:
                return self._avg[k][0], self._avg[k][1], k
        return None

    def util_basis(self, uid: str, m: pd.Timestamp) -> str:
        """'avg12' when the month's utilisation is the average of the last 12 actual months, else ''."""
        return "avg12" if (uid, m) in getattr(self, "avg_used", set()) else ""

    def last_entered(self, uid: str, tail: str | None = None):
        """Last month with utilisation entered (Historic_Utilization, up to the status month) for the unit,
        else its aircraft; None when nothing was ever entered."""
        tail = tail if tail is not None else self.tail_of.get(uid)
        for k in (uid, tail):
            h = self.hist.get(k) if k else None
            if h:
                return max(h)
        return None

    def _past_util(self, k: str, m: pd.Timestamp):
        """The technical projection's utilisation assumptions (Utilization row) for a month up to the
        status month — the same builder as the projection, run over the past months."""
        if not hasattr(self, "_past"):
            from fleet_erp.technical import engine as tech
            self._past = {}
            try:
                lo = min([_ms(l["delivery"]) for l in self.fm.leases if l.get("delivery") is not None]
                         + [self.as_of_month - pd.DateOffset(months=24)])
                dates = list(pd.date_range(lo, self.status_end, freq="ME"))
                for u, x in tech._build_utilisation(self.ds, dates, self.status_end).items():
                    self._past[u] = {_ms(dt): (float(fh), float(fc)) for dt, fh, fc in zip(x.dates, x.fh, x.fc)}
            except Exception:
                self._past = {}
        return self._past.get(k, {}).get(m)

    def estimate_util(self, uid: str, m: pd.Timestamp):
        """Estimate of a month up to the status month with no utilisation entered yet (after the last month
        entered for the unit / its aircraft): the projected utilisation of the unit / its aircraft (the
        technical projection's assumptions), else the average of the last 12 months of actual utilisation.
        (fh, fc, basis 'projection' | 'avg12') or None. A month before the last one entered (a hole in the
        history) or a unit with no utilisation ever entered is not estimated."""
        tail = self.tail_at(uid, m)
        last = self.last_entered(uid, tail)
        if last is None or m <= last or m > self.as_of_month:
            return None
        for k in (uid, tail):
            v = (self.proj_util.get(k, {}).get(m) or self._past_util(k, m)) if k else None
            if v is not None:
                fh, fc = v
                break
        else:
            a = self.avg_util(uid, tail)
            if a is None:
                return None
            fh, fc, _k = a
            basis = "avg12"
            off = self.hist_off_share(uid, m)
            return (fh * (1 - off), fc * (1 - off), basis) if off else (fh, fc, basis)
        off = self.hist_off_share(uid, m)
        return (fh * (1 - off), fc * (1 - off), "projection") if off else (fh, fc, "projection")

    def apu_hours(self, uid: str, m: pd.Timestamp, k_param: float | None = None):
        """APU running hours of one unit/month (APU_HR basis), or None when no data.
        Past months: the unit's own Historic_Utilization row = its hours as reported; a row inherited
        from the aircraft = its FH × Params ``apu_hr_per_fh``, else × the APU's (else the aircraft's)
        Utilization hours per FH, else × 1. Later months: the technical projection's APU hours (own
        Annual_APU_Hours / APU_Hours_Per_FH, the aircraft's when inherited) — the same hours its APU
        shop visits are projected on; inherited with ``apu_hr_per_fh`` → the aircraft's FH × it.
        Shop share as ``util``."""
        tail = self.tail_at(uid, m)
        if m <= self.as_of_month:
            u = self.util(uid, m)
            if u is None:
                return None
            fh, _fc, src, inh = u
            if src == "HISTORICAL" and not inh:
                return fh
            k = k_param or self.apu_ratio.get(uid) or (self.apu_ratio.get(tail) if tail else None) or 1.0
            return fh * k
        for k in (uid, tail):
            if k and m in self.proj_apuh.get(k, {}):
                h = self.proj_apuh[k][m]
                if k != uid and k_param:
                    h = self.proj_util[k][m][0] * k_param
                off = self.off_share(uid, m)
                return h * (1 - off) if off else h
        return None

    def llp_parts(self) -> dict:
        if self._llp_parts is None:
            from fleet_erp.technical import engine as tech
            try:
                self._llp_parts = tech.llp_parts(self.ds)
            except Exception:
                self._llp_parts = {}
        return self._llp_parts

    def units_on(self, tail: str) -> set:
        """Unit serials projected on an aircraft (engines, APU, landing gear …)."""
        if not hasattr(self, "_units_on"):
            self._units_on = {}
            for s_ in (getattr(self.proj, "unit_series", None) or []):
                self._units_on.setdefault(str(s_.get("tail")), set()).add(str(s_.get("unit_id")))
        return self._units_on.get(tail, set())

    # ── unit kind / type, event TAT (Events sheet) ──
    def unit_info(self, uid: str) -> tuple[str, str]:
        """(Unit_Kind, Unit_Type) of a unit: Components, the projection, Fleet (airframe / engine / APU)."""
        if not hasattr(self, "_uinfo"):
            info: dict[str, tuple[str, str]] = {}
            ev = getattr(self.proj, "events", None)
            if ev is not None and not ev.empty and {"Unit_ID", "Unit_Kind"} <= set(ev.columns):
                for r in ev.to_dict("records"):
                    info.setdefault(str(r.get("Unit_ID")), (str(r.get("Unit_Kind") or ""), str(r.get("Unit_Type") or "")))
            for s_ in (getattr(self.proj, "unit_series", None) or []):
                if s_.get("kind"):
                    info.setdefault(str(s_.get("unit_id")), (str(s_.get("kind") or ""), str(s_.get("unit_type") or "")))
            c = self.ds.get("Components")
            if c is not None and not c.empty:
                idc = "Component_ID" if "Component_ID" in c.columns else ("Unit_ID" if "Unit_ID" in c.columns else None)
                for r in (c.to_dict("records") if idc else []):
                    u = r.get(idc)
                    if u is None or (not isinstance(u, str) and pd.isna(u)):
                        continue
                    k, t = r.get("Unit_Kind"), r.get("Unit_Type")
                    k = "" if k is None or (not isinstance(k, str) and pd.isna(k)) else str(k).strip().upper()
                    t = "" if t is None or (not isinstance(t, str) and pd.isna(t)) else str(t).strip()
                    prev = info.get(str(u).strip(), ("", ""))
                    info[str(u).strip()] = (k or prev[0], t or prev[1])     # a blank type keeps the projection's
            f = self.ds.get("Fleet")
            if f is not None and not f.empty and "Tail" in f.columns:
                for r in f.to_dict("records"):
                    t = r.get("Tail")
                    if t is None or (not isinstance(t, str) and pd.isna(t)):
                        continue
                    fam = r.get("Aircraft_Family")
                    info.setdefault(str(t).strip(), ("AIRFRAME", "" if fam is None or (not isinstance(fam, str) and pd.isna(fam)) else str(fam).strip()))
                    for col, k in (("LHENG_ESN", "ENGINE"), ("RHENG_ESN", "ENGINE"), ("APU_SN", "APU")):
                        v = r.get(col)
                        if v is not None and not (not isinstance(v, str) and pd.isna(v)) and str(v).strip():
                            info.setdefault(str(v).strip(), (k, ""))
            # engine / APU without a Unit_Type: inferred from Thrust_Map / the aircraft family (#10)
            from fleet_erp.technical.engine import infer_unit_types
            self.inferred_types = infer_unit_types(self.ds)
            for u, inf in self.inferred_types.items():
                k0, t0 = info.get(u, (inf["kind"], ""))
                if not t0 and inf["type"]:
                    info[u] = (k0 or inf["kind"], inf["type"])
            self._uinfo = info
        return self._uinfo.get(uid, ("", ""))

    def event_tat(self, uid: str, eid: str) -> int:
        """TAT_Days of an event on a unit (Events sheet, by the unit's type); an LLP part takes the TAT of
        the engine shop visit it links to (Unit_Types LLP_Link_To_Event)."""
        if not hasattr(self, "_tat"):
            by_type, by_id, llp_link = {}, {}, {}
            ev = self.ds.get("Events")
            if ev is not None and not ev.empty and {"Event_ID", "TAT_Days"} <= set(ev.columns):
                for r in ev.to_dict("records"):
                    t = _f(r.get("TAT_Days"))
                    if t is None or t <= 0:
                        continue
                    e = str(r.get("Event_ID") or "").strip().upper()
                    by_type[(str(r.get("Unit_Type") or "").strip(), e)] = int(round(t))
                    by_id[e] = max(by_id.get(e, 0), int(round(t)))
            ut = self.ds.get("Unit_Types")
            if ut is not None and not ut.empty and {"Unit_Type", "LLP_Link_To_Event"} <= set(ut.columns):
                for r in ut.to_dict("records"):
                    v = r.get("LLP_Link_To_Event")
                    if v is not None and not (not isinstance(v, str) and pd.isna(v)) and str(v).strip():
                        llp_link[str(r.get("Unit_Type") or "").strip()] = str(v).strip().upper()
            self._tat = (by_type, by_id, llp_link)
        by_type, by_id, llp_link = self._tat
        typ = self.unit_info(uid)[1]
        e = eid.strip().upper()
        if e.startswith("LLP_"):
            e = llp_link.get(typ, "")
            if not e:
                return 0
        if (typ, e) in by_type:
            return by_type[(typ, e)]
        return by_id.get(e, 0)

    # ── shop visits (spec §5): projection + Event_History ──
    def visits(self) -> list[dict]:
        """Every shop visit: {visit_id, unit_id, tail, unit_kind, unit_type, start, return, tat_days,
        events [ids], costs {id: cost|None}, currencies {id: cur}, names {id: name}, source
        projected | actual_visit}. Projection: events of one unit with the same Date (return = the
        latest Return_Date, else Date + max TAT_Days). Event_History: rows of one unit with the same
        Event_Date (TAT from the Events sheet)."""
        if self._visit_list is not None:
            return self._visit_list
        out: list[dict] = []
        ev = getattr(self.proj, "events", None)
        if self.opts.get("projected_visits", True) and ev is not None and not ev.empty \
                and {"Unit_ID", "Date", "Event_ID"} <= set(ev.columns):
            groups: dict = {}
            for r in ev.to_dict("records"):
                d = pd.to_datetime(r.get("Date"), errors="coerce")
                if pd.isna(d):
                    continue
                groups.setdefault((str(r.get("Unit_ID")), pd.Timestamp(d).normalize()), []).append(r)
            for (u, d), rs in groups.items():
                tat = max(int(_f(r.get("TAT_Days")) or 0) for r in rs)
                rets = [pd.Timestamp(x).normalize() for x in (pd.to_datetime(r.get("Return_Date"), errors="coerce") for r in rs)
                        if not pd.isna(x)]
                ret = max(rets) if rets else d + pd.Timedelta(days=max(tat, 0))
                ret = max(ret, d)
                kind = next((str(r.get("Unit_Kind")) for r in rs if r.get("Unit_Kind") not in (None, "") and not pd.isna(r.get("Unit_Kind"))), "") \
                    or self.unit_info(u)[0]
                typ = next((str(r.get("Unit_Type")) for r in rs if r.get("Unit_Type") not in (None, "") and not pd.isna(r.get("Unit_Type"))), "") \
                    or self.unit_info(u)[1]
                tail = next((str(r.get("Tail")) for r in rs if r.get("Tail") not in (None, "") and not pd.isna(r.get("Tail"))), "")
                if tail in ("", "SPARE", "nan"):
                    tail = self.tail_of.get(u) or (u if kind == "AIRFRAME" else "")
                eids, costs, curs, names = [], {}, {}, {}
                for r in rs:
                    e = str(r.get("Event_ID"))
                    if e not in eids:
                        eids.append(e)
                    c = _f(r.get("Est_Cost"))
                    if c is not None:
                        costs[e] = c
                        cc = r.get("Cost_Currency")
                        curs[e] = "" if cc is None or (not isinstance(cc, str) and pd.isna(cc)) else str(cc)
                    names[e] = str(r.get("Event") or e)
                out.append({"visit_id": f"{u}|{d:%Y-%m-%d}", "unit_id": u, "tail": tail, "unit_kind": kind.upper(),
                            "unit_type": typ, "start": d, "return": ret, "tat_days": int((ret - d).days),
                            "events": eids, "costs": costs, "currencies": curs, "names": names,
                            "source": "projected"})
        groups = {}
        for e in self._hist_rows:
            groups.setdefault((str(e["unit_id"]), pd.Timestamp(e["date"]).normalize()), []).append(e)
        for (u, d), rs in groups.items():
            eids, costs, curs = [], {}, {}
            for e in rs:
                eid = str(e["event_id"])
                if eid not in eids:
                    eids.append(eid)
                if e.get("cost") is not None:
                    costs[eid] = costs.get(eid, 0.0) + float(e["cost"])
                    if e.get("currency"):
                        curs[eid] = str(e["currency"]).upper()
            tat = max([self.event_tat(u, x) for x in eids] or [0])
            kind, typ = self.unit_info(u)
            tail = self.tail_of.get(u) or (u if kind == "AIRFRAME" else "")
            out.append({"visit_id": f"{u}|{d:%Y-%m-%d}", "unit_id": u, "tail": tail, "unit_kind": kind.upper(),
                        "unit_type": typ, "start": d, "return": d + pd.Timedelta(days=tat), "tat_days": tat,
                        "events": eids, "costs": costs, "currencies": curs, "names": {x: x for x in eids},
                        "source": "actual_visit"})
        out.sort(key=lambda v: (v["start"], v["unit_id"]))
        self._visit_list = out
        return out

    def in_shop_days(self, uid: str, m: pd.Timestamp) -> int:
        """Days of month m the unit is off: its own visits ∪ its tail's airframe visits, overlaps once.
        Months after the status month: projected visits (as the flying share); up to it: recorded ones."""
        from fleet_erp.technical import engine as tech
        tail = self.tail_of.get(uid) or uid
        proj_side = m > self.as_of_month
        iv = [(v["start"], v["return"]) for v in self.visits()
              if (v["source"] == "projected") == proj_side and v["return"] > v["start"]
              and (v["unit_id"] == uid or (v["unit_kind"] == "AIRFRAME" and (v["tail"] == tail or v["unit_id"] == tail)))]
        if not iv:
            return 0
        nxt = m + pd.offsets.MonthBegin(1)
        return int(round(tech.off_union(m, nxt, iv) * (nxt - m).days))

    # ── current status (spec §4) ──
    def has_status(self, uid: str, eid: str) -> bool:
        """A Unit_Status row (unit, event) with a counter, or an Event_History row; LLP = LLP_Registry."""
        if not hasattr(self, "_status"):
            have, llp = set(), set()
            us = self.ds.get("Unit_Status")
            cols = ("SLSV_FH", "SLSV_FC", "SLSV_Months", "SLSV_APUH", "TSN", "CSN", "CSN_At_LSV", "TSN_At_LSV")
            if us is not None and not us.empty and "Unit_ID" in us.columns:
                for r in us.to_dict("records"):
                    lsv = r.get("Last_SV_Date")
                    dated = lsv is not None and not pd.isna(pd.to_datetime(lsv, errors="coerce"))
                    if dated or any(_f(r.get(c)) is not None for c in cols):
                        have.add((str(r.get("Unit_ID")).strip(), str(r.get("Event_ID")).strip().upper()))
            try:
                from fleet_erp.consistency import event_history
                for e in event_history(self.ds):
                    have.add((str(e["unit_id"]), str(e["event_id"]).upper()))
            except Exception:
                pass
            lr = self.ds.get("LLP_Registry")
            if lr is not None and not lr.empty and "Unit_ID" in lr.columns:
                llp = {str(x).strip() for x in lr["Unit_ID"].dropna()}
            self._status = (have, llp)
        have, llp = self._status
        if eid.upper().startswith("LLP"):
            return uid in llp
        return (uid, eid.upper()) in have

    def status_counter(self, uid: str, eid: str, key: str):
        """(value, as_of) of TSN ('tsn') / CSN ('csn') in Unit_Status: the row of that event, else any
        row of the unit. None when absent."""
        us = self.ds.get("Unit_Status")
        if us is None or us.empty or "Unit_ID" not in us.columns:
            return None
        col = "TSN" if key == "tsn" else "CSN"
        if col not in us.columns:
            return None
        rows = [r for r in us.to_dict("records") if str(r.get("Unit_ID")).strip() == uid and _f(r.get(col)) is not None]
        rows.sort(key=lambda r: 0 if str(r.get("Event_ID")).strip().upper() == eid.upper() else 1)
        if not rows:
            return None
        r = rows[0]
        d = pd.to_datetime(r.get("TSN_CSN_As_Of"), errors="coerce") if "TSN_CSN_As_Of" in us.columns else None
        return _f(r.get(col)), (None if d is None or pd.isna(d) else pd.Timestamp(d))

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


def _reserve_visits(ctx, lease, uid, eid, pool) -> list[dict]:
    """Shop visits claimed from one reserve (spec §5): {visits, eids, claim_month, claim_date, flags}.
    Unit = the reserve's unit (LLP: its LLP_<sn> parts); a combined rate (``pool``) = any unit of the
    lease asset with a covered event — visits returning the same month form one claim. Visits starting
    outside [delivery, redelivery] give no claim; back after redelivery → claimed at redelivery."""
    want = {i.upper() for i in pool} if pool else None
    tail = lease["asset_id"]
    dlv, rdl = lease["delivery"], lease["redelivery"]
    rd = _ms(rdl)
    out: list[dict] = []
    for v in ctx.visits():
        u = v["unit_id"]
        if pool:
            if not (v["tail"] == tail or u in (uid, tail) or u in ctx.units_on(tail)):
                continue
            eids = [e for e in v["events"] if e.upper() in want]
        elif eid.upper() == "LLP":
            eids = [e for e in v["events"] if e.upper().startswith("LLP_")] if u == uid else []
        else:
            eids = [e for e in v["events"] if e == eid] if u == uid else []
        if not eids or v["start"] < dlv or v["start"] > rdl:
            continue
        if v["source"] == "projected" and ctx.opts.get("require_status") and not pool \
                and not ctx.has_status(uid, eid):
            continue
        cm, cdate, flags = _ms(v["return"]), v["return"], []
        if _ms(v["start"]) <= rd < cm:                  # started in the lease, back after redelivery
            cm, cdate, flags = rd, rdl, ["claimed_at_redelivery"]
        if v["source"] == "projected" and ctx.provisions is not None and cm > ctx.as_of_month:
            from fleet_erp.financial import provisions as _pv
            r = _pv.is_replaced(ctx.provisions, lease, uid, cm)
            if r is not None:
                ctx.issues.append(("INFO", f"Lease {lease['lease_id']}: {eid} shop visit of {uid} ({cm:%Y-%m}) not "
                                           f"claimed — engine replaced by the lessor (provision {r['provision_id']}); "
                                           "MR keeps accruing."))
                continue
        out.append({"visits": [v], "eids": [(v, e) for e in eids], "claim_month": cm, "claim_date": cdate,
                    "flags": flags})
    if pool:                                            # one claim per month for a combined rate
        merged: dict = {}
        for x in out:
            m = merged.get(x["claim_month"])
            if m is None:
                merged[x["claim_month"]] = x
            else:
                m["visits"] += x["visits"]
                m["eids"] += x["eids"]
                m["claim_date"] = max(m["claim_date"], x["claim_date"])
                m["flags"] = sorted(set(m["flags"]) | set(x["flags"]))
        out = list(merged.values())
    out.sort(key=lambda x: (x["visits"][0]["start"], x["claim_month"]))
    return out


CLAIM_BALANCE_AT = ("return", "induction")


def claim_balance_at(params: dict | None, lease: dict | None = None) -> str:
    """Which balance a computed claim draws on: the rate's Params ``claim_balance_at``, else the
    lease's (Leases Params), else "return" (the balance in the claim month — the engine's default)."""
    for p in ((params or {}), ((lease or {}).get("params") or {})):
        v = str(p.get("claim_balance_at") or "").strip().lower()
        if v in CLAIM_BALANCE_AT:
            return v
        if v in ("removal", "induction_date", "shop_entry"):
            return "induction"
    return "return"


def _ymd_s(d) -> str | None:
    try:
        return None if d is None or pd.isna(d) else pd.Timestamp(d).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return None


_REOPENED = re.compile(r"^(.*) reopened$")


_MOVE_ONLY = ("TRANSFER", "CLOSE_KEPT")


def _drop_reopened(rows: list[dict]) -> list[dict]:
    """MR_Ledger rows posted for an approved invoice line that was reopened: the reversal row
    (Reference "<ref> reopened") and the rows it takes back (Reference "<ref>", same reserve) both
    drop out, so the month shows its estimate again (the rows stay in MR_Ledger as the trail)."""
    gone = set()
    for g in rows:
        mt = _REOPENED.match(str(g.get("reference") or ""))
        if mt:
            gone.add((g["lease_id"], g["event_id"], str(g.get("unit_id") or ""), mt.group(1)))
    if not gone:
        return rows
    out = []
    for g in rows:
        ref = str(g.get("reference") or "")
        mt = _REOPENED.match(ref)
        base = mt.group(1) if mt else ref
        if (g["lease_id"], g["event_id"], str(g.get("unit_id") or ""), base) in gone:
            continue
        out.append(g)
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
    k = ctx._ev_kind.get(eid.upper(), "")
    if not k:
        # not in the Events sheet: LLP → ENGINE, APU* → APU (the same rule as the labels on every screen)
        from fleet_erp.financial.labels import event_kind
        k = event_kind(eid)
    return k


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


def _ec_lookup(ctx, lease, uid: str, e: str, year: int, pool: bool = False):
    """Event_Costs row for one event of a visit (spec §1.2): the first unit (the visited unit; with
    ``pool`` also the tail and the units on it) and (kind, type) candidate with an active row.
    → ``event_costs.lookup`` dict or None."""
    from fleet_erp.financial import event_costs as ec
    if not hasattr(ctx, "_ec_rows"):
        try:
            ctx._ec_rows = ec.rows(ctx.ds)
        except Exception:
            ctx._ec_rows = []
    if not ctx._ec_rows or e.upper().startswith("LLP_"):       # LLP parts: the LLP catalogue
        return None
    tail = lease.get("asset_id") if lease else None
    units = list(dict.fromkeys([uid] + ([tail] if pool and tail else [])
                               + (sorted(ctx.units_on(tail)) if pool and tail else [])))
    for u in units:
        for k, t in _unit_kinds_types(ctx, lease or {}, u, e):
            hit = ec.lookup(ctx._ec_rows, k, t, e, year)
            if hit is not None:
                return hit
    return None


def _table_cost(ctx, lease, uid: str, eids, m: pd.Timestamp, pool: bool):
    """Visit cost from Event_Costs (docs/finance/CASHFLOW_INVOICE_PLAN.md §1): the sum over the
    events of the visit, each on the first unit (the reserve's unit, the tail, the units on it)
    with an active row; ``m`` = the visit start (its year prices the row). → (amount, currency) or
    None (no sheet / no active row)."""
    total, cur, hit = 0.0, "", False
    for e in sorted(eids):
        got = _ec_lookup(ctx, lease, uid, e, m.year, pool)
        if got is not None:
            total += got["amount"]
            cur = cur or got["currency"]
            hit = True
    return (r2(total), cur) if hit else None


def _lease_event_cost(p: dict, lev, lease, visit_start):
    """The lease's own visit cost (Lease_Events Params ``event_cost``) escalated to the visit month:
    anniversaries of ``event_cost_date`` (else Rate_Start_Date, else Delivery_Date) up to the visit
    month, at ``event_cost_escalation_pct`` (else the rate's Escalation_Pct). None when not set."""
    c = _num((p or {}).get("event_cost"))
    if c is None:
        return None
    cpct = _num(p.get("event_cost_escalation_pct"))
    return escalate(float(c), _date_or(p.get("event_cost_date"), (lev or {}).get("rate_start") or lease["delivery"]),
                    None, ((lev or {}).get("esc_pct") or 0.0) if cpct is None else cpct, _ms(visit_start), "Annual")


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
    # before Period 1's start (rent charged from a later date than delivery): the rates run in Period 1
    if periods and d < min(p["start"] for p in periods):
        return min(periods, key=lambda p: p["start"])["period_no"]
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
        # nothing before Record_From (the escalation still counts from the period's own start)
        s0 = max(p["start"], lease["record_start"]) if lease.get("record_from") is not None else p["start"]
        if s0 > p["end"]:
            continue
        for m, frac in _span_months(s0, p["end"]):
            if frac <= 0:
                continue
            rate = escalate(p["rent"], base, p["esc_date"], p["esc_pct"], m, p.get("esc_freq"))
            out.append(_line(lease, None, None, month=m, type="RENT", amount=r2(rate * frac),
                             units=frac, rate=rate, currency=p.get("currency") or lease["currency"],
                             period_no=p["period_no"],
                             source="HISTORICAL" if m <= ctx.as_of_month else "PROJECTED",
                             cf_source="estimate" if m <= ctx.as_of_month else "projected",
                             quantity_unit="MONTH", flags=[] if frac == 1 else ["part_month"],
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
    # Period 1's Period_Start is the date rent is charged from (alignment #4); the rates (MR) are not
    # tied to it: lease months before it belong to the first period for the rates
    first = min(periods, key=lambda p: p["start"]) if periods else None
    m = _ms(dlv)
    while m <= _ms(rdl):
        dim = calendar.monthrange(m.year, m.month)[1]
        me = m + pd.Timedelta(days=dim - 1)
        for p in periods:
            a = max(m, dlv if p is first else p["start"], dlv)
            if start_date is not None:
                a = max(a, start_date)
            b = min(me, p["end"], rdl)
            if b < a:
                continue
            v = _variant(levs, p["period_no"])
            if v is None:
                continue
            out.append({"month": m, "period_no": p["period_no"], "frac": ((b - a).days + 1) / dim,
                        "d": a, "lev": v})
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
        if r["rate"] is not None and lev["adjustment_method"] == "ANNUAL_TRUE_UP":
            # annual adjustment: the Rate entered is the RATE CHARGED all year (flat until the next
            # adjustment date), even when the row also names a table — the table is used for the
            # yearly adjustment only
            res = "provisional"
        elif r["rate_table_id"]:
            if r["rate"] is not None:
                ctx.issues.append(("WARNING", f"{where}: both Rate and Rate_Table_ID — {lev['method']} uses "
                                              "the table."))
            res = ""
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
        # same date: under an annual adjustment the rate charged (provisional) wins over a table row
        k = (r["effective_from"], 1 if r["unit_id"] else 0, 1 if kind == "provisional" else 0, r.get("row", 0))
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


def _charge_from(lev, rh_rows):
    """First day the rate is charged (alignment #4): Charge_From_Date (an installed unit's rate), else
    Rate_Start_Date, else the first Rate_History Effective_From of the reserve, else None (from delivery)."""
    if lev.get("charge_from") is not None:
        return lev["charge_from"]
    if lev.get("rate_start") is not None:
        return lev["rate_start"]
    eff = [r["effective_from"] for r in (rh_rows or []) if r.get("effective_from") is not None]
    return min(eff) if eff else None


# ── when a rate is charged and how it is paid (engine / APU replacement, EOL ↔ MR by date) ──

_DAY = pd.Timedelta(days=1)


def mr_window(lev):
    """(first day, last day) the rate is paid as MR — None for a rate never paid as MR. Blank ends are
    None (open). Charge_From_Date / Rate_End_Date bound it; Params type_change_date / type_change_to
    switch MR → EOL (MR ends the day before) or EOL → MR (MR from that date)."""
    lo, hi = lev.get("charge_from"), lev.get("rate_end")
    tc = lev.get("type_change")
    if lev.get("payment_type", "MR") == "MR":
        if tc and tc["to"] == "EOL":
            end = tc["date"] - _DAY
            hi = end if hi is None else min(hi, end)
    else:
        if not (tc and tc["to"] == "MR"):
            return None
        lo = tc["date"] if lo is None else max(lo, tc["date"])
    if lo is not None and hi is not None and hi < lo:
        return None
    return lo, hi


def is_mr_rate(lev) -> bool:
    """The rate is paid as MR at some point (an MR row, or an EOL row that changes to MR)."""
    return mr_window(lev) is not None


def eol_settlement(lev, lease):
    """When the rate's EOL compensation is paid: ("change", date) for an EOL rate that becomes MR
    (settled on the change date), ("removal", day after Rate_End_Date) for an EOL rate whose unit left the
    lease before redelivery (condition on the removal date), ("after_change", redelivery) for an MR rate that becomes EOL (the
    utilisation after the change, at redelivery), ("redelivery", redelivery) for a plain EOL rate,
    None for a plain MR rate."""
    tc = lev.get("type_change")
    if lev.get("payment_type") == "EOL":
        if tc and tc["to"] == "MR":
            return ("change", tc["date"])
        end = lev.get("rate_end")
        if end is not None and end < lease["redelivery"]:
            return ("removal", end + _DAY)          # the unit left the lease: its EOL is settled then
        return ("redelivery", lease["redelivery"])
    if tc and tc["to"] == "EOL":
        return ("after_change", lease["redelivery"])
    return None


def rate_in_force(lev, a, b) -> bool:
    """The rate is charged on at least one day of [a, b] (Charge_From_Date / Rate_End_Date / paused)."""
    lo, hi = lev.get("charge_from"), lev.get("rate_end")
    a2, b2 = max(a, lo) if lo is not None else a, min(b, hi) if hi is not None else b
    if b2 < a2:
        return False
    return _days_charged(a2, b2, lev.get("paused") or ()) > 0


def _days_charged(a, b, paused) -> int:
    """Days of [a, b] (inclusive) outside the paused intervals."""
    if b < a:
        return 0
    n = (b - a).days + 1
    for p0, p1 in paused or ():
        x, y = max(a, p0), min(b, p1)
        if y >= x:
            n -= (y - x).days + 1
    return max(n, 0)


def _month_rows(lev, lease, uid, ctx, low, issues, start=None, only=None, slices=None, charge_from=None,
                window=None):
    """Per lease month (or per given slice): utilisation, ratio, derate, units, escalation factor.
    ``window`` = (last day charged or None, paused intervals): days after it / inside a pause are not
    charged (the slice's fraction shrinks; a slice with no day left is skipped)."""
    hi, paused = (window or (None, ()))
    rows, prev_ratio, missing = [], None, 0
    apu_k = _f((lev["params"] or {}).get("apu_hr_per_fh"))
    # a flat rate or a per-APU-hour rate never uses the FH/FC ratio: no "ratio undefined" note on its months
    ratio_free = lev["basis"] == "APU_HR" or str(lev.get("method") or "").upper() == "FLAT"
    undefined = 0
    # no accrual before the rate applies (Rate_Start_Date); none either in months without utilisation
    rs = charge_from if charge_from is not None else lev.get("rate_start")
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
        if first is not None and m == first and rs > sl["d"]:
            # the rate starts inside the month: only the days from its start are charged
            dim = calendar.monthrange(m.year, m.month)[1]
            end_day = sl["d"].day - 1 + int(round(frac * dim))
            frac = max(0.0, (end_day - rs.day + 1) / dim)
            if frac <= 0:
                continue
            sl = {**sl, "frac": frac, "d": rs}
        if hi is not None or paused:
            # the rate ends (Rate_End_Date / a change to EOL) or pauses inside the slice: only its days count
            dim = calendar.monthrange(m.year, m.month)[1]
            a = sl["d"]
            b = a + pd.Timedelta(days=int(round(frac * dim)) - 1)
            n0 = (b - a).days + 1
            n = _days_charged(a, b if hi is None else min(b, hi), paused)
            if n <= 0:
                continue
            if n != n0:
                frac = n / dim
                sl = {**sl, "frac": frac}
        u = ctx.util(uid, m)
        est = None
        if u is None and ctx.strict and m <= ctx.as_of_month and ctx.opts.get("estimate_missing"):
            # a month up to the status month with no utilisation entered (Actual & projected / Projected):
            # estimated from the projected utilisation, marked as such
            est = ctx.estimate_util(uid, m)
            if est is not None:
                u = (est[0], est[1], "PROJECTED", True)
        if u is None and not (lev["basis"] == "MONTH" and ctx.month_without_util):
            if ctx.strict and m <= ctx.as_of_month:
                # performed month without Historic_Utilization: no accrual, shown as 0 (flag no_utilisation)
                ratio = prev_ratio if prev_ratio is not None else low
                rows.append({"month": m, "fh": 0.0, "fc": 0.0, "ratio": ratio, "derate": ctx.derate(uid, m),
                             "units": 0.0, "frac": frac, "d": sl["d"], "period_no": sl["period_no"],
                             "factor": _factor(lev, lease, m), "source": "HISTORICAL", "note": "no utilisation",
                             "no_util": True})
                continue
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
                if ratio_free:
                    undefined += 1
                else:
                    note = "ratio undefined (FC = 0)"
        prev_ratio = ratio
        if lev["basis"] == "MONTH":
            units = frac
        elif lev["basis"] == "FC":
            units = fc * frac
        elif lev["basis"] == "APU_HR":
            h = ctx.apu_hours(uid, m, apu_k) if u is not None else None
            units = (fh if h is None else h) * frac
        else:
            units = fh * frac
        row = {"month": m, "fh": fh * frac, "fc": fc * frac, "ratio": ratio,
               "derate": ctx.derate(uid, m), "units": units, "frac": frac,
               "d": sl["d"], "period_no": sl["period_no"],
               "factor": _factor(lev, lease, m), "source": src, "note": note}
        if est is not None:
            row["estimated"] = True
            row["util_note"] = "Estimate · no utilisation entered" + (
                " (average of the last 12 months of actual utilisation)" if est[2] == "avg12" else
                " (projected utilisation)")
        elif m > ctx.as_of_month and ctx.util_basis(uid, m) == "avg12":
            row["util_note"] = "projected from the average of the last 12 months of actual utilisation"
        rows.append(row)
    if missing:
        issues.append(("WARNING", f"Lease {lease['lease_id']} {lev['event_id']} {uid}: no utilisation "
                                  f"for {missing} lease month(s) — no MR accrued there."))
    if undefined and lev["basis"] == "APU_HR":
        ctx_key = ("ratio_undefined", lease["lease_id"], lev["event_id"], uid)
        if ctx_key not in ctx._warned_missing:
            ctx._warned_missing.add(ctx_key)
            issues.append(("INFO", f"Lease {lease['lease_id']} {lev['event_id']} {uid}: no cycles (FC = 0) in "
                                   f"{undefined} month(s) — the FH/FC ratio is undefined there; this per-APU-hour "
                                   "rate does not use it."))
    return rows


def _flag(ctx, code, severity, sheet, key, field, file_value, derived_value, message):
    ctx.flags.append({"code": code, "severity": severity, "sheet": sheet, "key": key, "field": field,
                      "file_value": file_value, "derived_value": derived_value, "db_value": None,
                      "message": message})


def _mr_lines(levs, lease, uid, ctx, issues, n_units: int = 1, deposits: list[dict] | None = None,
              eol_settle: str | None = None) -> list[dict]:
    """One MR reserve (lease, event, unit) across all periods — opening_balances_and_ledger.md,
    lease_periods.md, rate_history.md, mr_accrual_and_claims.md. Accrues only while the rate is paid as
    MR (``mr_window``: Charge_From_Date, Rate_End_Date, a change of payment type); ``deposits`` = EOL
    payments added to the reserve on their date ({date, line}: the EOL_COMP cash line, Params
    eol_to_reserve). Nothing before the lease's Record_From. ``eol_settle`` (an MR rate that became EOL):
    the balance stays (claimable) until redelivery, then "offset_against_eol" (EOL_OFFSET, set against the
    end-of-lease payment) or "retained_by_lessor" (MR_RETAINED, no cash)."""
    deposits = list(deposits or [])
    rstart = lease.get("record_start") if lease.get("record_from") is not None else None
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

    # ── 1. entered balances (spec §7): every MR_Opening_Balances row resets the running balance at the
    #       close of its date — also after As_Of_Date; a row before delivery stands at delivery ──
    obs = [o for o in _rows_for([o for o in fm.opening_balances if o["lease_id"] == lid
                                 and o["event_id"] == eid], lev_unit, uid, n_units)]
    ok_obs = [o for o in obs if not (o["currency"] and o["currency"] != lease["currency"])]   # C11 — excluded
    legacy = _f((lev0["params"] or {}).get("opening_balance"))
    start_month = None
    opening, opening_row = 0.0, None
    resets: dict[pd.Timestamp, dict] = {}
    for o in sorted(ok_obs, key=lambda o: o["as_of"]):
        if o["as_of"] < lease["delivery"] or (rstart is not None and o["as_of"] <= rstart):
            # before delivery / on or before Record_From: the balance the reserve starts from
            opening_row, opening = o, float(o["balance"])
        elif o["as_of"] <= lease["redelivery"]:
            resets[_ms(o["as_of"])] = o                          # the latest row of a month wins
    if opening_row is not None and opening_row["as_of"] < lease["delivery"]:
        issues.append(("INFO", f"MR_Opening_Balances {key}: dated before delivery — balance stands at "
                               "delivery."))
    if not ok_obs and legacy is not None:
        opening, start_month = legacy, ctx.as_of_month
    last_entered = max((o["as_of"] for o in ok_obs), default=None)

    # ── 2. ledger (spec §8): each row replaces the computed line of its month and reserve, any month ──
    led_all = [g for g in _rows_for(_drop_reopened([g for g in fm.ledger if g["lease_id"] == lid
                                                    and g["event_id"] == eid]), lev_unit, uid, n_units)
               if not (g["currency"] and g["currency"] != lease["currency"])]                # C11 — excluded
    if rstart is not None:
        early = [g for g in led_all if g["date"] < rstart]
        if early:
            led_all = [g for g in led_all if g["date"] >= rstart]
            issues.append(("INFO", f"Lease {lid} {eid} {uid}: {len(early)} MR_Ledger row(s) before Record_From "
                                   f"{rstart:%Y-%m-%d} — not recorded (the opening balance holds them)."))
    ledger: dict[pd.Timestamp, list[dict]] = {}
    inside = 0
    for g in led_all:
        if last_entered is not None and g["date"] <= last_entered:
            inside += 1
        ledger.setdefault(_ms(g["date"]), []).append(g)
    if inside:
        issues.append(("INFO", f"Lease {lid} {eid} {uid}: {inside} MR_Ledger row(s) on/before the opening "
                               "balance date (already in the entered balance)."))
    claim_refs = {g["reference"] for g in led_all if g["type"] == "CLAIM" and g["reference"]}
    led_claim_months = sorted({_ms(g["date"]) for g in led_all if g["type"] in ("CLAIM", "REIMBURSEMENT")})

    # ── 3. computed slices, per governing Lease_Events row (from the reserve start) ──
    slices = _slices(lease, periods, levs, start_date=rstart)
    if start_month is not None:
        slices = [s for s in slices if s["month"] >= start_month]
    rows: list[dict] = []
    adj_by_month: dict[pd.Timestamp, list[dict]] = {}
    for v in levs:
        win = mr_window(v)
        mine = [s for s in slices if s["lev"] is v] if win is not None else []
        if not mine:
            continue
        rate_fn, low = _rate_fn(v, fm)
        rh_rows = _rh_rows(fm, lease, eid, v["unit_id"], uid)
        cf = _charge_from(v, rh_rows)
        if win[0] is not None:
            cf = win[0] if cf is None else max(cf, win[0])
        rv_all = _month_rows(v, lease, uid, ctx, low, issues, slices=mine, charge_from=cf,
                             window=(win[1], v.get("paused") or ()))
        if not rv_all:
            continue
        rv = [r for r in rv_all if not r.get("no_util")]
        nu = [r for r in rv_all if r.get("no_util")]
        adj = base.get(v["adjustment_method"]) if v["adjustment_method"] else None
        actx = None
        if adj is not None and rv:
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
        for r, p in list(zip(rv, prov)) + [(x, None) for x in nu]:
            rh = _rh_at(rh_rows, r["d"], r["period_no"], v, lease, ctx) if rh_rows else None
            rate = _rh_rate(rh, v, fm, lease, r["ratio"], r["derate"], r["d"], low) if rh else None
            if rh is not None and rate is not None and _rh_usable(rh, v, lease, ctx) == "provisional":
                rate = rh["rate"]         # the RATE CHARGED: as entered, flat until the next adjustment date
            if rate is not None:
                r["accrued_rate"], r["rh"] = rate, rh
            else:
                b = p if p is not None else rate_fn(r["ratio"], r["derate"])
                r["base_rate"] = b
                r["accrued_rate"] = b * r["factor"]
            r["billed_rate"] = r["accrued_rate"]
            r["lev"], r["adj"] = v, (adj if not r.get("no_util") else None)
        if actx is not None:
            for ln in adj.compute(actx):
                adj_by_month.setdefault(ln["month"], []).append(ln)
        rows += rv_all
    rows.sort(key=lambda r: (r["month"], r["d"]))
    if not rows and not ledger and not ok_obs and not deposits:
        return []
    comp: dict[pd.Timestamp, list[dict]] = {}
    for r in rows:
        comp.setdefault(r["month"], []).append(r)

    # ── 4. shop visits claimed from this reserve (spec §5 / §13a) ──
    pool = covers(lev0)
    rvs = _reserve_visits(ctx, lease, uid, eid, pool)
    # an installed unit's reserve (Charge_From_Date): visits started before it came onto the lease are not
    # claimed from it; nothing is claimed before Record_From
    cfs = [v["charge_from"] for v in levs if v.get("charge_from") is not None]
    if cfs and len(cfs) == len(levs):
        rvs = [x for x in rvs if x["visits"][0]["start"] >= min(cfs)]
    if rstart is not None:
        rvs = [x for x in rvs if x["claim_date"] >= rstart]
    for i, x in enumerate(rvs):
        # a claim already entered in MR_Ledger for that visit wins (no double claim): a ledger claim
        # dated from the visit month up to the next visit, or in the claim month
        lo = _ms(x["visits"][0]["start"])
        hi = _ms(rvs[i + 1]["visits"][0]["start"]) if i + 1 < len(rvs) else None
        x["ledger"] = any((lo <= cm and (hi is None or cm < hi)) or cm == x["claim_month"] for cm in led_claim_months)
    claims_by_month: dict[pd.Timestamp, list[dict]] = {}
    for x in rvs:
        claims_by_month.setdefault(x["claim_month"], []).append(x)
    to_reserve = (lev0["params"] or {}).get("adj_to_reserve", True) not in (False, "false", "False", 0, "no", "No")
    acc_by_m: dict[pd.Timestamp, float] = {}              # what accrued into the balance, per month

    # ── 5. Gap (spec §6, Combined): one line in the status month ──
    S = ctx.as_of_month
    gap = None
    if ctx.opts.get("gap") and lev0["basis"] in ("FH", "FC", "APU_HR") and S in comp:
        gap = _gap_info(ctx, uid, eid, lev0["basis"])

    out: list[dict] = []
    bal = opening
    contributed = False
    dep_by_month: dict[pd.Timestamp, list[dict]] = {}
    for dp in deposits:
        dep_by_month.setdefault(_ms(dp["date"]), []).append(dp)
    months = sorted(set(comp) | set(ledger) | set(claims_by_month) | set(resets) | set(dep_by_month))
    rdl_m = _ms(lease["redelivery"])
    if eol_settle and months and months[-1] < rdl_m:
        # MR → EOL: the balance line runs on to redelivery (still claimable), settled there
        months = sorted(set(months) | set(pd.date_range(months[-1], rdl_m, freq="MS")))
    for m in months:
        hist = m <= S
        dim = calendar.monthrange(m.year, m.month)[1]
        m_end = m + pd.Timedelta(days=dim - 1)
        g_rows = ledger.get(m, [])
        sl = comp.get(m, [])
        pno = sl[-1]["period_no"] if sl else _period_at(periods, max(m, lease["delivery"]))
        tag_m = "actual" if any(g["type"] not in _MOVE_ONLY for g in g_rows) else ("history" if hist else "projected")
        src_m = "estimate" if hist else "projected"
        reset = resets.get(m)
        D = reset["as_of"] if reset is not None else None
        before = D.day / dim if D is not None else 0.0
        st = {"y": None}
        if D is not None:
            st["y"] = bal                                   # computed balance up to D
            bal = float(reset["balance"])                   # entered balance at the close of D

        def move(delta, date, _D=D):
            """Post a movement dated ``date``; on/before an entered date it is inside the entered figure."""
            nonlocal bal
            if _D is not None and date is not None and date <= _D:
                st["y"] += delta
                return st["y"]
            bal += delta
            return bal

        def at(date, _D=D):
            return st["y"] if (_D is not None and date is not None and date <= _D) else bal

        def accrue(a, _D=D, _b=before, _m=m, sl=None, _dim=dim):
            nonlocal bal
            if _D is None:
                bal += a
                acc_by_m[_m] = acc_by_m.get(_m, 0.0) + a
            else:                                           # cash in full; only the share after D builds the balance
                if sl is not None:
                    # the share of the slice's own days on or before D (a rate charged from / until a date
                    # inside the month covers only part of it)
                    n = int(round(sl["frac"] * _dim))
                    if n > 0:
                        end = sl["d"] + pd.Timedelta(days=n - 1)
                        _b = max(0, (min(_D, end) - sl["d"]).days + 1) / n
                st["y"] += r2(a * _b)
                bal += r2(a * (1 - _b))
                acc_by_m[_m] = acc_by_m.get(_m, 0.0) + r2(a * (1 - _b))
            return bal

        def led_line(g, t, amt, bal_after, extra=""):
            return _line(lease, uid, eid, month=m, type=t, amount=r2(amt), balance_after=r2(bal_after),
                         tag="actual", source="HISTORICAL", period_no=pno,
                         currency=g["currency"] or lease["currency"], cf_source="invoiced", flags=[],
                         note="; ".join(x for x in (f"MR_Ledger {g['type'].replace('_', ' ').capitalize()}", g["reference"],
                                                    extra, g["notes"]) if x))

        shop = ctx.in_shop_days(uid, m) if ctx.detail else None
        qunit = _QTY_UNIT.get(lev0["basis"])
        acc_lines: list[dict] = []
        # accrual: the ledger (invoiced) replaces the computed estimate of this month
        acc = [g for g in g_rows if g["type"] == "ACCRUAL"]
        est = r2(sum(r2(r["accrued_rate"] * r["units"]) for r in sl)) if sl else None
        if acc:
            tot = sum(float(g["amount"]) for g in acc)
            for i, g in enumerate(acc):
                b = accrue(float(g["amount"]))
                if g["amount"] < 0:
                    issues.append(("WARNING", f"MR_Ledger {key} {g['reference']}: negative Accrual "
                                              "(credit note)."))
                ln = led_line(g, "MR_ACCRUAL", g["amount"], b)
                ln.update(in_shop_days=shop, quantity_unit=qunit)
                if i == 0 and sl:                                  # our quantity and rate stay
                    ln.update(units=sum(r["units"] for r in sl), rate=sl[-1]["accrued_rate"],
                              ratio=sl[-1]["ratio"], derate=sl[-1]["derate"])
                    if abs(r2(tot) - est) >= 0.005:
                        ln["estimate_amount"] = est
                        if flag_difference(tot, est):
                            ln["flags"].append("invoice_difference")
                if shop:
                    ln["flags"].append("in_shop")
                acc_lines.append(ln)
                out.append(ln)
        else:
            for r in sl:
                v, rh = r["lev"], r.get("rh")
                amt = r2(r["accrued_rate"] * r["units"])
                b = accrue(amt, sl=r)
                fl = (["no_utilisation"] if r.get("no_util") else []) + (["estimated"] if r.get("estimated") else []) \
                    + (["part_month"] if r["frac"] < 1 else []) \
                    + (["ratio_undefined"] if r["note"] == "ratio undefined (FC = 0)" else []) + (["in_shop"] if shop else [])
                ln = _line(lease, uid, eid, month=m, type="MR_ACCRUAL", amount=amt,
                           units=None if r.get("no_util") else r["units"], rate=r["accrued_rate"], ratio=r["ratio"],
                           derate=r["derate"], source=r["source"], period_no=r["period_no"],
                           balance_after=r2(b), cf_source=src_m, flags=fl, in_shop_days=shop, quantity_unit=qunit,
                           note="; ".join(x for x in (
                               f"{v['method']} per {v['basis']}"
                               + (" (rate charged, adjusted annually)" if r["adj"] is not None else ""),
                               (f"Rate_History {rh['effective_from']:%Y-%m-%d}"
                                + (f" {rh['reason']}" if rh["reason"] else "")) if rh else "",
                               "part month" if r["frac"] < 1 else "",
                               r["note"], r.get("util_note", "")) if x))
                acc_lines.append(ln)
                out.append(ln)
        # Gap in the status month, after its accrual
        if gap is not None and m == S:
            tgt = acc_lines or None
            if gap.get("differs"):
                for ln in (tgt or []):
                    ln.setdefault("flags", []).append("status_date_differs")
            if gap["kind"] == "unknown":
                for ln in (tgt or []):
                    ln.setdefault("flags", []).append("gap_unknown")
            elif gap["kind"] == "negative":
                for ln in (tgt or []):
                    ln.setdefault("flags", []).append("gap_negative")
                    ln["note"] = "; ".join(x for x in (ln["note"], gap["text"]) if x)
            elif gap["kind"] == "positive":
                rate = sl[-1]["accrued_rate"]
                amt = r2(gap["qty"] * rate)
                b = move(amt, m_end)
                acc_by_m[m] = acc_by_m.get(m, 0.0) + amt
                out.append(_line(lease, uid, eid, month=m, type="GAP", amount=amt, units=gap["qty"], rate=rate,
                                 ratio=sl[-1]["ratio"], derate=sl[-1]["derate"], source="HISTORICAL", period_no=pno,
                                 balance_after=r2(b), cf_source="estimate", quantity_unit=qunit,
                                 flags=(["status_date_differs"] if gap.get("differs") else []), note=gap["text"]))
        # an EOL payment added to the reserve on its date (Params eol_to_reserve): the cash line itself
        for dp in dep_by_month.get(m, []):
            b = move(float(dp["line"]["amount"]), dp["date"])
            out.append({**dp["line"], "balance_after": r2(b),
                        "note": "; ".join(x for x in (dp["line"].get("note"), "added to the MR reserve (claimable)") if x)})
        # adjustment
        adj_l = [g for g in g_rows if g["type"] == "ADJUSTMENT"]
        for g in adj_l:
            b = move(float(g["amount"]), g["date"])
            out.append(led_line(g, "ADJ_DEBIT" if g["amount"] >= 0 else "ADJ_CREDIT", g["amount"], b))
        comp_adj = adj_by_month.pop(m, [])
        if comp_adj and adj_l:
            issues.append(("INFO", f"Lease {lid} {eid} {uid}: computed adjustment {m:%Y-%m} replaced by the "
                                   "MR_Ledger Adjustment."))
        elif comp_adj:
            for ln in comp_adj:
                b = move(ln["amount"], m) if to_reserve else at(m)
                out.append({**{c: None for c in LINE_COLUMNS}, **ln, "period_no": pno,
                            "balance_after": r2(b), "cf_source": src_m, "flags": []})
        # claims / reimbursements / payments (ledger)
        for g in g_rows:
            t = g["type"]
            if t == "CLAIM" or (t == "REIMBURSEMENT" and g["reference"] not in claim_refs):
                if t == "REIMBURSEMENT":
                    issues.append(("INFO", f"MR_Ledger {key} {g['reference']}: Reimbursement without a matching "
                                           "Claim — treated as Claim + Reimbursement."))
                b = move(-abs(float(g["amount"])), g["date"])
                ln = led_line(g, "MR_CLAIM", -abs(float(g["amount"])), b)
                if "approved invoice" not in (g["notes"] or "").lower():
                    ln["cf_source"] = "actual_visit"
                out.append(ln)
                if b < -0.005:
                    _flag(ctx, "C10", "warning", "MR_Ledger", f"{key}|{g['date']:%Y-%m-%d}|{g['reference']}",
                          "Amount", float(g["amount"]), r2(b + abs(float(g["amount"]))),
                          f"MR_Ledger {key} {g['reference']}: claim {abs(float(g['amount'])):,.2f} exceeds the "
                          f"reserve balance — balance {r2(b):,.2f}.")
            if t == "REIMBURSEMENT" and g["reference"] in claim_refs:
                out.append(led_line(g, "MR_REIMBURSEMENT", -abs(float(g["amount"])), at(g["date"]),
                                    "matches claim — cash only"))
            if t == "PAYMENT":
                out.append(led_line(g, "MR_PAYMENT", g["amount"], at(g["date"]), "cash only"))
            if t == "TRANSFER":
                # a balance moved to / from another reserve (Reference CARRY-…): signed, no cash
                b = move(float(g["amount"]), g["date"])
                out.append({**led_line(g, "MR_TRANSFER", g["amount"], b,
                                       "moved to another unit" if g["amount"] < 0 else "moved from another unit"),
                            "cf_source": "entered"})
            if t in ("CLOSE_PAID", "CLOSE_KEPT"):
                b = move(-abs(float(g["amount"])), g["date"])
                out.append({**led_line(g, "BALANCE_CLOSED" if t == "CLOSE_PAID" else "BALANCE_KEPT", -abs(float(g["amount"])), b,
                                       "balance closed, paid to the airline" if t == "CLOSE_PAID"
                                       else "balance closed, kept by the lessor (no cash)"),
                            "cf_source": "entered"})
        # computed claims at the shop visits returning this month (docs/finance/mr_accrual_and_claims.md —
        # reimbursement basis, lessor contribution; spec §5: lesser of the visit cost)
        for x in claims_by_month.get(m, []):
            if x["ledger"]:
                continue
            v = _variant(levs, pno) or lev0
            p = v["params"] or {}
            date = x["claim_date"]
            vis = x["visits"]
            actual = all(y["source"] == "actual_visit" for y in vis)
            src = "HISTORICAL" if hist else "PROJECTED"
            csrc = "actual_visit" if actual else "projected"
            vid = vis[0]["visit_id"]
            lesser = str(p.get("reimbursement") or "full").lower() == "lesser_of_cost"
            xflags = list(x["flags"])
            # visit cost (spec §1.3): Event_History → the lease's event_cost → Event_Costs
            cost, ccur, cost_src = None, "", ""
            hc = [y["costs"].get(e) for y, e in x["eids"] if y["source"] == "actual_visit"]
            hc = [c for c in hc if c is not None]
            if hc:
                cost, cost_src = sum(hc), "actual cost (Event_History)"
                ccur = next((y["currencies"].get(e) for y, e in x["eids"] if y["currencies"].get(e)), "")
            if cost is None:
                lc_ = _lease_event_cost(p, v, lease, vis[0]["start"])
                if lc_ is not None:
                    cost, cost_src = lc_, "estimated event cost"
            if cost is None and not llp_use:
                tot, hit = 0.0, False
                for y, e in x["eids"]:
                    got = _ec_lookup(ctx, lease, y["unit_id"], e, y["start"].year, bool(pool))
                    if got is not None:
                        tot += got["amount"]
                        ccur = ccur or got["currency"]
                        hit = True
                if hit:
                    cost, cost_src = r2(tot), "event cost (Event_Costs)"
            if ccur and ccur != str(lease["currency"] or "").upper():
                xflags.append("cost_currency_differs")
                what = "Event_Costs cost" if cost_src.startswith("event cost") else (cost_src or "event cost")
                issues.append(("WARNING", f"Lease {lid} {eid} {uid}: {what} in {ccur}, the reserve "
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
                                 period_no=pno, balance_after=r2(at(date)), cf_source=csrc, visit_id=vid,
                                 flags=list(xflags),
                                 note="lessor contribution at first shop visit" + (" (escalated)" if esc else " (fixed)")
                                 + (f"; {cost_src} {r2(cost):.2f}" if cost is not None else "")))
            cur = at(date)
            # balance the claim draws on (Params claim_balance_at): "return" (default — the balance in the
            # claim month, as before) or "induction" (MR for utilisation after the induction month stays
            # in the reserve)
            ind = _ms(min(y["start"] for y in vis))
            after_ind = r2(sum(a for mm, a in acc_by_m.items() if ind < mm <= m))
            bal_ind = cur - min(max(after_ind, 0.0), max(cur, 0.0))
            at_mode = claim_balance_at(p, lease)
            excl = cur - bal_ind if at_mode == "induction" else 0.0
            basis = {"balance_at": at_mode, "balance": r2(cur - excl), "balance_return": r2(cur),
                     "balance_induction": r2(bal_ind), "induction_date": _ymd_s(min(y["start"] for y in vis)),
                     "claim_date": _ymd_s(date), "cost": r2(cost) if cost is not None else None,
                     "cost_left": r2(left) if left is not None else None, "cap": v["cap"],
                     "lessor_contribution": r2(cost - left) if cost is not None and left is not None else None,
                     "reimbursable": bool(v["reimbursable"]), "lesser_of_cost": lesser}
            if llp_use and v["reimbursable"]:
                room = (cur - excl) if v["cap"] is None else min(cur - excl, v["cap"])
                for y, e in x["eids"]:
                    sn = e[4:]
                    pc = y["costs"].get(e)
                    if pc is None:
                        pc = next((q["price"] for q in (llp["parts"] if llp else []) if str(q["sn"]) == sn), None)
                    if pc is None:
                        issues.append(("WARNING", f"Lease {lid} LLP {uid}: no cost for {y['names'].get(e, e)} ({m:%Y-%m}) — not claimed."))
                        continue
                    vm = _ms(y["start"])
                    if y["source"] != "actual_visit":
                        part = next((q for q in ctx.llp_parts().get(uid, []) if str(q["sn"]) == sn), None)
                        if part and part.get("prices"):              # catalogue price of the visit year; after the last year + Escalation %
                            from fleet_erp.technical import engine as tech
                            pr, _y = tech.price_in(part["prices"], vm.year)
                            pc = pr * (1 + (v["esc_pct"] or 0) / 100) ** max(0, vm.year - max(part["prices"]))
                        else:
                            pc = pc * _factor(v, lease, vm)          # catalogue price, escalated like the rate
                    w = llp_w.get(sn)
                    if llp_use == "per_llp" and w is not None:
                        share = max(w * (cur - excl + sum(llp_claimed.values())) - llp_claimed.get(sn, 0.0), 0.0)
                        claim = min(pc, share, room, max(cur - excl, 0.0))
                        why = f"its own share {r2(share):,.2f}"
                    else:
                        claim = min(pc, room, max(cur - excl, 0.0))
                        why = f"engine LLP reserve {r2(cur - excl):,.2f}"
                    if claim <= 0:
                        continue
                    cur = move(-claim, date)
                    room -= claim
                    llp_claimed[sn] = llp_claimed.get(sn, 0.0) + claim
                    out.append(_line(lease, uid, eid, month=m, type="MR_CLAIM", amount=r2(-claim),
                                     source=src, period_no=pno, balance_after=r2(cur), cf_source=csrc,
                                     visit_id=y["visit_id"], flags=list(xflags),
                                     claim_basis={**basis, "cost": r2(pc), "cost_left": r2(pc)},
                                     note=f"claim at replacement of {y['names'].get(e, e)}"
                                          + (" (Event_History)" if y["source"] == "actual_visit" else " (projected)")
                                          + f"; cost {r2(pc):,.2f}, from {why}"))
            elif v["reimbursable"] and cur - excl > 0:
                cur_all, cur = cur, cur - excl
                claim = cur if v["cap"] is None else min(cur, v["cap"])
                why = ""
                if v["cap"] is not None and claim < cur and claim == v["cap"]:
                    xflags.append("cap_binding")
                if lesser:
                    if left is None:
                        issues.append(("WARNING", f"Lease {lid} {eid} {uid}: reimbursement is the lesser of the event "
                                                  "cost and the reserve, but no event cost is known — full balance used."))
                    else:
                        claim = min(claim, max(left, 0.0))
                        why = f"lesser of {cost_src} {r2(left):.2f}" + (" (after lessor contribution)" if left != cost else "") \
                              + f" and reserve {r2(cur):.2f}"
                if lesser and left is not None:
                    newb = move(-claim, date)                       # the rest stays in the reserve
                    tail_note = f"; {r2(newb):.2f} stays in the reserve" if newb > 0 else ""
                else:
                    tail_note = f"; {r2(cur - claim):.2f} above cap forfeited" if claim < cur else ""
                    if claim < cur:
                        xflags.append("above_cap_forfeited")
                    newb = move(-cur, date)
                cur = cur_all
                evs = sorted({e for _y, e in x["eids"]})
                out.append(_line(lease, uid, eid, month=m, type="MR_CLAIM", amount=r2(-claim),
                                 source=src, period_no=pno, balance_after=r2(newb), cf_source=csrc, visit_id=vid,
                                 flags=xflags, claim_basis=basis,
                                 note="; ".join(z for z in (
                                     "claim at shop visit" + (f" of {', '.join(evs)}" if pool else "")
                                     + (" (Event_History)" if actual else " (projected)")
                                     + (" — back after redelivery" if "claimed_at_redelivery" in xflags else ""),
                                     why) if z)
                                 + tail_note))
        if eol_settle and m == rdl_m and bal > 0.005:
            held = r2(bal)
            b = move(-held, lease["redelivery"])
            if eol_settle == "retained_by_lessor":
                out.append(_line(lease, uid, eid, month=m, type="MR_RETAINED", amount=held, balance_after=r2(b),
                                 source="PROJECTED" if not hist else "HISTORICAL", period_no=pno, tag=tag_m,
                                 cf_source=src_m, flags=[], note=f"MR balance {held:,.2f} kept by the lessor at redelivery"))
            else:
                out.append(_line(lease, uid, eid, month=m, type="EOL_OFFSET", amount=-held, balance_after=r2(b),
                                 source="PROJECTED" if not hist else "HISTORICAL", period_no=pno, tag=tag_m,
                                 cf_source=src_m, flags=[],
                                 note=f"MR balance {held:,.2f} set against the end-of-lease payment"))
        bl = _line(lease, uid, eid, month=m, type="MR_BALANCE", amount=r2(bal),
                   source=sl[-1]["source"] if sl else ("HISTORICAL" if hist else "PROJECTED"), period_no=pno,
                   balance_after=r2(bal), tag=tag_m, note="end-of-month reserve balance", cf_source=src_m, flags=[])
        if D is not None:
            y = r2(st["y"])
            bl.update(tag="actual", flags=["balance_entered"],
                      note=f"entered {r2(reset['balance']):,.2f} on {D:%Y-%m-%d}; computed {y:,.2f}; difference "
                           f"{r2(float(reset['balance']) - y):,.2f}")
        elif opening_row is not None and m == months[0]:
            bl["flags"] = ["balance_entered"]
            bl["note"] = (f"opening balance {r2(opening_row['balance']):,.2f} entered on "
                          f"{opening_row['as_of']:%Y-%m-%d} "
                          + ("(before delivery)" if opening_row["as_of"] < lease["delivery"] else "(record start)"))
        out.append(bl)
    for m, lns in sorted(adj_by_month.items()):      # posting month had no accrual row
        for ln in lns:
            out.append({**{c: None for c in LINE_COLUMNS}, **ln,
                        "period_no": _period_at(periods, max(m, lease["delivery"]))})
    if out and out[-1]["type"] == "MR_BALANCE" and out[-1]["month"] == _ms(lease["redelivery"]) and not eol_settle:
        out[-1]["note"] = "end-of-lease balance — retained by lessor"
    return out


def _gap_info(ctx, uid: str, eid: str, basis: str) -> dict | None:
    """Gap in the status month S (spec §6). None = no status (no Gap, no flag);
    {kind: unknown | negative | positive | none, qty, text, differs}."""
    key = "csn" if basis == "FC" else "tsn"
    word = "CSN" if key == "csn" else "TSN"
    unit = "FC" if basis == "FC" else ("APUH" if basis == "APU_HR" else "FH")
    st = ctx.status_counter(uid, eid, key)
    if st is None:
        return None
    status, as_of = st
    differs = as_of is not None and _ms(as_of) != ctx.as_of_month
    own = ctx.hist.get(uid, {})
    tail = ctx.tail_of.get(uid)
    src = own if own else ctx.hist.get(tail, {})
    B = max((mm for mm in src if mm <= ctx.as_of_month), default=None)
    cnt = ctx.hist_counters.get(uid, {})
    Rs = [mm for mm, c in cnt.items() if B is not None and mm <= B and c.get(key) is not None]
    if not Rs:
        return {"kind": "unknown", "differs": differs}
    R = max(Rs)
    flown = 0.0
    mm = R + pd.DateOffset(months=1)
    while mm <= B:
        for k in (uid, tail):
            if k and mm in ctx.hist.get(k, {}):
                fh, fc = ctx.hist[k][mm]
                flown += fc if key == "csn" else fh
                break
        mm = mm + pd.DateOffset(months=1)
    expected = cnt[R][key] + flown
    gap = status - expected
    fmt = (lambda x: f"{x:,.0f}") if key == "csn" else (lambda x: f"{x:,.1f}")
    if gap >= 1.0:
        return {"kind": "positive", "qty": round(gap, 6), "differs": differs,
                "text": f"status {word} {fmt(status)} − expected {fmt(expected)} ({word} {fmt(cnt[R][key])} at "
                        f"{R:%Y-%m} + flown to {B:%Y-%m}) = {fmt(gap)} {unit} not yet billed"}
    if gap <= -1.0:
        return {"kind": "negative", "qty": round(gap, 6), "differs": differs,
                "text": f"status {word} {fmt(status)} is {fmt(-gap)} {unit} below {fmt(expected)} — not credited"}
    return {"kind": "none", "differs": differs}


def _eol_lines(lev, lease, uid, ctx, issues, mode: str = "redelivery", at=None) -> list[dict]:
    """EOL compensation of one unit. ``mode``: "redelivery" (plain EOL, at the end of the lease),
    "change" (an EOL rate that becomes MR on ``at``: the condition used up to the day before, settled on
    ``at``), "after_change" (an MR rate that became EOL: at redelivery, only the utilisation since the
    change counts unless a shop visit followed it). Params eol_paid_amount / eol_paid_date replace the
    computed amount. Each line carries ``_date`` (the payment date)."""
    if lev.get("currency"):
        lease = {**lease, "currency": lev["currency"]}
    eid = lev["event_id"]
    proj = ctx.proj
    dated = mode in ("change", "removal")          # settled on a date before redelivery (condition the day before)
    pay = at if (dated and at is not None) else lease["redelivery"]
    periods = _periods(lease, ctx)
    qunit = _QTY_UNIT.get(lev["basis"])
    tc = lev.get("type_change")
    why = {"change": f"EOL up to the change to MR on {pay:%Y-%m-%d}",
           "removal": f"EOL of {uid} settled at removal on {(pay - _DAY):%Y-%m-%d}",
           "after_change": f"EOL since the change from MR on {tc['date']:%Y-%m-%d}" if tc else "EOL"}.get(mode, "")
    paid = lev.get("eol_paid")
    if paid is not None:                       # the amount actually paid (entered) wins
        pm = _ms(paid["date"])
        return [_line(lease, uid, eid, month=pm, type="EOL_COMP", amount=r2(paid["amount"]),
                      source="HISTORICAL" if pm <= ctx.as_of_month else "PROJECTED", tag="actual",
                      cf_source="invoiced", flags=[], quantity_unit=qunit, period_no=_period_at(periods, paid["date"]),
                      note="; ".join(x for x in ("EOL paid (entered)", why) if x), _date=paid["date"])]
    if eid.upper() == "LLP":
        issues.append(("INFO", f"Lease {lease['lease_id']}: EOL on LLPs is not supported in phase 1."))
        return []
    if dated:
        if pay < ctx.as_of:
            what = f"changed to MR on {pay:%Y-%m-%d}" if mode == "change" else f"removed on {(pay - _DAY):%Y-%m-%d}"
            issues.append(("INFO", f"Lease {lease['lease_id']} EOL {eid} {uid}: {what} "
                                   "(before the data date) — enter the EOL amount paid to show it."))
            return []
    elif lease["redelivery"] < ctx.as_of:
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
    if series.get("no_status"):
        issues.append(("WARNING", f"Lease {lease['lease_id']} EOL {eid} {uid}: no status for this event "
                                  "(no Unit_Status, Event_History or last shop visit date) — EOL not computed."))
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
    # condition measured at redelivery, or on the day before the change to MR / the day of removal
    meas = (pay - _DAY) if dated else lease["redelivery"]
    rme = (meas + pd.offsets.MonthEnd(0)).normalize()
    if rme > dates[-1]:
        issues.append(("WARNING", f"Lease {lease['lease_id']} EOL {eid} {uid}: "
                                  + ("redelivery" if not dated else f"the settlement date ({pay:%Y-%m-%d})")
                                  + " beyond the projection horizon — EOL not computed."))
        return []
    i = int(np.searchsorted([d.value for d in dates], rme.value, side="right")) - 1
    i = max(i, 0)
    used_at_return = float(series["series"][i])
    dim_meas = calendar.monthrange(meas.year, meas.month)[1]
    if dated and meas.day != dim_meas and i >= 1 and dates[i - 1] == (rme - pd.offsets.MonthEnd(1)).normalize():
        # a date inside the month: the month is split by days (as a replacement is)
        prev = float(series["series"][i - 1])
        used_at_return = prev + (used_at_return - prev) * meas.day / dim_meas
    dc = lev["delivery_condition"] or 0.0
    delta = used_at_return - dc
    extra = ""

    # rate period: max(delivery, last SV of this event inside the lease) → redelivery (or the change)
    rate_fn, low = _rate_fn(lev, ctx.fm)
    svs = [d for d in _sv_months(proj, uid, eid)
           if _ms(lease["delivery"]) <= d <= _ms(pay)]
    start = max(svs) if svs else None
    if dated:
        rows = _month_rows(lev, lease, uid, ctx, low, [], start=start, window=(meas, ()))
        rows = [r for r in rows if r["month"] <= _ms(meas)]
    else:
        rows = _month_rows(lev, lease, uid, ctx, low, [], start=start)
    fh = sum(r["fh"] for r in rows)
    fc = sum(r["fc"] for r in rows)
    ders = [r["derate"] for r in rows if r["derate"] is not None]
    ratio = fh / fc if fc > 0 else low
    derate = float(np.mean(ders)) if ders else ctx.derate(uid, _ms(pay))
    rate = rate_fn(ratio, derate) * _factor(lev, lease, pay)
    rh = _rh_at(_rh_rows(ctx.fm, lease, eid, lev["unit_id"], uid), pay,
                _period_at(periods, pay), lev, lease, ctx)
    if rh is not None:
        r_rh = _rh_rate(rh, lev, ctx.fm, lease, ratio, derate, pay, low)
        if r_rh is not None:
            rate = r_rh
    if mode == "after_change" and tc:
        # MR paid for the utilisation before the change: only what was used since it is compensated,
        # unless a shop visit after the change restored the condition (then the whole condition counts)
        D = tc["date"]
        sv_after = any(v["unit_id"] == uid and eid in v["events"] and D <= v["start"] <= lease["redelivery"]
                       for v in ctx.visits())
        if not sv_after:
            flown = sum(r["units"] for r in _month_rows(lev, lease, uid, ctx, low, [], charge_from=D))
            delta = used_at_return - max(dc, used_at_return - flown)
            extra = f"; used since the change {flown:.1f} {want}"
    comp = delta * rate
    if lev["eol_direction"] == "ONE_WAY":
        comp = max(comp, 0.0)
    src = "HISTORICAL" if _ms(pay) <= ctx.as_of_month else "PROJECTED"
    return [_line(lease, uid, eid, month=_ms(pay), type="EOL_COMP",
                  amount=r2(comp), units=delta, rate=rate, ratio=ratio, derate=derate,
                  source=src if dated else "PROJECTED", tag="projected", cf_source="projected", flags=[],
                  quantity_unit=qunit,
                  period_no=_period_at(periods, pay),
                  note="; ".join(x for x in (
                      f"{lev['eol_direction']}: used {used_at_return:.1f} {want} at "
                      + ({"change": "the change", "removal": "removal"}.get(mode, "return"))
                      + f" − delivery condition {dc:.1f}" + extra, why) if x),
                  _date=pay)]


def _rate_lines(levs, lease, uid, ctx, issues, periods, n_units: int) -> list[dict]:
    """Lines of one rate (rows of one event / unit / payment type, all periods) on one unit: MR accrual,
    reserve and claims while it is paid as MR; the EOL compensation when it is paid as EOL — a one-off
    cash item, or (Params eol_to_reserve) added to the rate's MR reserve on its payment date."""
    src = next((v for v in levs if v.get("type_change")), levs[0])
    st = eol_settlement(src, lease)
    eol: list[dict] = []
    to_reserve = False
    if st is not None:
        mode, at = st
        v = _variant(levs, _period_at(periods, at))
        if v is not None:
            if src.get("type_change") and not v.get("type_change"):
                v = {**v, "type_change": src["type_change"]}
            eol = _eol_lines(v, lease, uid, ctx, issues, mode=mode, at=at)
            to_reserve = bool(v.get("eol_to_reserve"))
    out: list[dict] = []
    deposits = []
    if eol and to_reserve:
        for ln in eol:
            if float(ln["amount"]) < 0:
                # MIRROR in the airline's favour: the lessor pays the airline (cash); the reserve starts at 0
                out.append({**ln, "note": "; ".join(x for x in (ln.get("note"), "paid to the airline; the reserve starts at 0")
                                                     if x)})
            else:
                deposits.append({"date": ln["_date"], "line": ln})
    else:
        out += eol
    settle = None
    if st is not None and st[0] == "after_change":
        settle = src.get("mr_balance_at_eol") or "offset_against_eol"
    if any(is_mr_rate(v) for v in levs) or deposits:
        out += _mr_lines(levs, lease, uid, ctx, issues, n_units=n_units, deposits=deposits, eol_settle=settle)
    return out


# ─────────────────────────────────────────────────────────────
# Orchestration
# ─────────────────────────────────────────────────────────────

def _approved_invoice_ledger(ds, fm) -> list[dict]:
    """Approved Invoice_Lines (Approved = Yes) not yet posted to MR_Ledger (Reference
    ``<Invoice_No>/<Line_No>``), as ledger rows: MR ≥ 0 → Accrual, MR < 0 → Claim, Adjustment →
    Adjustment (the same rows approval posts — reconcile.approved_invoice_effects)."""
    inv = ds.get("Invoice_Lines") if ds is not None else None
    if inv is None or inv.empty or "Approved" not in [str(c).strip() for c in inv.columns]:
        return []
    from fleet_erp.financial.reconcile import approved_invoice_effects
    try:
        _ch, rows = approved_invoice_effects(inv)
    except Exception:
        return []
    have = {(g["lease_id"], g["event_id"], g["reference"]) for g in fm.ledger if g["reference"]}
    out = []
    for r in rows:
        if (r["Lease_ID"], r["Event_ID"], r["Reference"]) in have:
            continue
        out.append({"lease_id": r["Lease_ID"], "event_id": r["Event_ID"], "unit_id": r["Unit_ID"] or "",
                    "date": pd.Timestamp(r["Date"]), "type": r["Type"].upper(), "reference": r["Reference"],
                    "amount": float(r["Amount"]), "currency": (r["Currency"] or "").upper(),
                    "notes": "from approved invoice"})
    return out


def run_full(ds, proj, use_ledger: bool = True, opts: dict | None = None) -> FinanceResult:
    """Model + lines + issues. Never raises. ``use_ledger=False`` ignores MR_Ledger actuals
    (computed values only — what invoices are reconciled against). ``opts``: see the module
    docstring (per-asset cash flow options); None = the classic run."""
    fm = load_model(ds)
    if not use_ledger:
        fm.ledger = []
    elif (opts or {}).get("invoices"):
        fm.ledger = fm.ledger + _approved_invoice_ledger(ds, fm)
    issues = list(fm.issues)
    if not fm.active:
        return FinanceResult(fm, empty_lines(), issues)
    try:
        ctx = _Ctx(ds, proj, fm, opts)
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
                        out += _rate_lines(levs, lease, uid, ctx, issues, periods, len(units))
                except Exception as exc:
                    issues.append(("ERROR", f"Lease {lease['lease_id']} {lev['event_id']}: {exc}"))
        issues += ctx.issues
        flags = ctx.flags
        cols = LINE_COLUMNS + (DETAIL_COLUMNS if ctx.detail else [])
        df = pd.DataFrame(out, columns=cols) if out else pd.DataFrame(columns=cols)
        if not df.empty:
            later = df["month"] > ctx.as_of_month
            df["tag"] = df["tag"].where(df["tag"].notna(), np.where(later, "projected", "history"))
            df["line_type"] = df["type"].map(LINE_TYPE).fillna("Other")
            df["period_no"] = df["period_no"].astype(object)
            df["_o"] = df["type"].map(_TYPE_ORDER).fillna(9)
            df = (df.sort_values(["lease_id", "month", "unit_id", "event_id", "_o"],
                                 na_position="first", kind="stable")
                  .drop(columns="_o").reset_index(drop=True))
        res = FinanceResult(fm, df, issues, flags)
        res.ctx = ctx
        return res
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
    rec_m = _ms(lease["record_start"]) if lease.get("record_from") is not None else None
    for seg in pv.segments(ctx.provisions, lease):
        lines = pv.reduction_lines(seg, by_month, lease["redelivery"], lease["currency"])
        if rec_m is not None:                   # nothing before Record_From
            lines = [ln for ln in lines if ln["month"] >= rec_m]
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
        if lev.get("rate_end") is not None:          # a rate that ended (unit removed): no reminder after it
            hi = lev["rate_end"] if hi is None else min(hi, lev["rate_end"])
            if hi < start:
                continue
        if lev["esc_pct"]:
            stepped(lev["esc_date"], lev.get("esc_freq"), lo, "RATE_ESCALATION", lease, lev["event_id"],
                    f"{lev['payment_type']} rate +{lev['esc_pct']}% ({lev.get('esc_freq') or 'Annual'})",
                    lo=lo, hi=hi, period_no=lev.get("period_no"))
        if lev["adjustment_method"]:
            stepped(lev["adjustment_date"], "Annual", None, "ADJUSTMENT", lease, lev["event_id"],
                    lev["adjustment_method"], hi=hi, period_no=lev.get("period_no"))
    return sorted(out, key=lambda r: (r["date"], r["lease_id"], r["kind"]))
