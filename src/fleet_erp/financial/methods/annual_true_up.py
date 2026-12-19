"""ANNUAL_TRUE_UP — provisional rate during the contract year, reconciled once a year.

Spec: docs/finance/adjustment_ANNUAL_TRUE_UP.md
- Reconciliation dates Rₙ = Adjustment_Date + n years (n ≥ 0). Contract year Yₙ = the
  lease months before Rₙ's month and on/after Rₙ₋₁'s month (12 months, clipped to the
  lease; lease months before the first year join the first year). The adjustment of Yₙ is
  dated the LAST month of Yₙ (the month before Rₙ's month) and uses the year's full
  utilisation, that month included (estimated when not entered, re-done when it is); the
  adjusted rate applies from Rₙ. Lease months after the last Rₙ form a stub year
  reconciled in the redelivery (last lease) month.
- Year ratio = ΣFH / ΣFC of the year's lease-fraction-weighted months (actual months + months
  estimated / projected when no utilisation is entered; the note gives how many are projected);
  derate = simple mean of monthly values.
- Provisional rate for Yₙ = rate_method(previous year's ratio, derate). First year: the
  asset's previous 12 HISTORICAL months, else Params initial_ratio / initial_derate,
  else the first month's ratio/derate. A year with ΣFC = 0 → no true-up; provisional
  carried forward.
- ADJ = Σ_m (R_act × factor_m − billed_m) × units_m, rounded 2 dp (billed_m = the accrued rate = the RATE
  CHARGED: a Rate_History rate row (held flat until the next adjustment date), else R_prov × factor_m —
  rate_history.md step 6); one line type ANNUAL_ADJUSTMENT ("Annual adjustment": > 0 debit to the lessee,
  < 0 credit), 0 → no line; dated the last month of Yₙ; it moves the reserve balance.
- Next year's rate charged = this year's adjusted rate escalated (R_prov of the next year = R_act of this
  year, × the next year's escalation factor), unless a newer Rate_History row exists.
- No Adjustment_Date: Rₙ = 1 January (year end).
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

import pandas as pd

from fleet_erp.financial.base import Method, Param, register


def _r2(x: float) -> float:
    return float(Decimal(repr(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _agg(rows):
    fh = sum(r.get("fh") or 0.0 for r in rows)
    fc = sum(r.get("fc") or 0.0 for r in rows)
    ders = [r["derate"] for r in rows if r.get("derate") is not None]
    return (fh / fc if fc > 0 else None), (sum(ders) / len(ders) if ders else None)


@register
class AnnualTrueUp(Method):
    id = "ANNUAL_TRUE_UP"
    label = "Annual true-up"
    description = ("Pay a provisional rate based on last year's flying, then once a year "
                   "settle the difference against the rate for the year's actual flying.")
    category = "ADJUSTMENT"
    params = [
        Param("adjustment_date", "First reconciliation date", "date", required=True,
              help="Lease_Events Adjustment_Date; repeats every year."),
        Param("initial_ratio", "First-year FH:FC ratio", "number", unit="FH/FC",
              help="Provisional ratio for the first year when there is no history."),
        Param("initial_derate", "First-year derate", "number", unit="%",
              help="Provisional derate for the first year when there is no history."),
    ]

    # ctx (built by financial.engine): months [{month, fh, fc, ratio, derate, units,
    # factor, accrued_rate?, source}], prior(month) -> {fh, fc, derate, source} | None,
    # rate_fn(ratio, derate) -> base rate, adjustment_date, params, line (identity fields).

    def _years(self, ctx) -> list[tuple[pd.Timestamp, list[int]]]:
        anchor = pd.Timestamp(ctx["adjustment_date"]).normalize()
        months = ctx["months"]
        if not months:
            return []
        last = months[-1]["month"]
        groups: dict[pd.Timestamp, list[int]] = {}
        for i, r in enumerate(months):
            n = 0
            while (anchor + pd.DateOffset(years=n)).replace(day=1) <= r["month"]:
                n += 1
            # posted in the LAST month of the year (the month before Rₙ's month), on the year's full
            # utilisation; the adjusted rate (escalated) applies from Rₙ
            post = (anchor + pd.DateOffset(years=n)).replace(day=1) - pd.DateOffset(months=1)
            if post > last:                 # stub year → reconciled in the last lease month
                post = last
            groups.setdefault(post, []).append(i)
        return sorted(groups.items())

    def _schedule(self, ctx):
        """[(post_month, idx, prov_ratio, prov_derate, year_ratio, year_derate)]."""
        months = ctx["months"]
        out = []
        prev = None
        for k, (post, idx) in enumerate(self._years(ctx)):
            rows = [months[i] for i in idx]
            if prev is None:
                first = rows[0]["month"]
                hist = [ctx["prior"](first - pd.DateOffset(months=j)) for j in range(1, 13)]
                hist = [h for h in hist if h is not None and h.get("source") == "HISTORICAL"]
                pr, pd_ = _agg(hist) if hist else (None, None)
                if pr is None:
                    pr = self.param(ctx, "initial_ratio")
                    pd_ = self.param(ctx, "initial_derate")
                if pr is None:
                    pr, pd_ = rows[0]["ratio"], rows[0]["derate"]
                prev = (pr, pd_)
            yr, yd = _agg(rows)
            out.append((post, idx, prev[0], prev[1], yr, yd))
            if yr is not None:
                prev = (yr, yd)            # next year's provisional = this year's actual
        return out

    def provisional(self, ctx) -> list:
        """Base (un-escalated) provisional rate per lease month."""
        res: list = [None] * len(ctx["months"])
        for post, idx, pr, pd_, _yr, _yd in self._schedule(ctx):
            base = ctx["rate_fn"](pr, pd_)
            for i in idx:
                res[i] = base
        return res

    def compute(self, ctx) -> list[dict]:
        months = ctx["months"]
        lines = []
        for post, idx, pr, pd_, yr, yd in self._schedule(ctx):
            if yr is None:                  # ΣFC = 0 → no true-up
                continue
            rows = [months[i] for i in idx]
            r_act, r_prov = ctx["rate_fn"](yr, yd), ctx["rate_fn"](pr, pd_)
            # rate_history.md step 6: billed_m = the rate actually used for the accrual (a
            # Rate_History provisional row, else computed provisional × factor).
            amount = _r2(sum((r_act * r["factor"] - r.get("billed_rate", r_prov * r["factor"])) * r["units"]
                             for r in rows))
            if amount == 0:
                continue
            # months of the year not on actual utilisation (projected, or estimated with none entered)
            n_proj = sum(1 for r in rows if r.get("source") != "HISTORICAL" or r.get("estimated"))
            lines.append({
                **ctx["line"],
                "month": post,
                # one line type for both signs (alignment #8): > 0 debit to the lessee, < 0 credit
                "type": "ANNUAL_ADJUSTMENT",
                "amount": amount,
                "units": sum(r["units"] for r in rows),
                # per unit: adjusted rate − rate charged (of the year's last month)
                "rate": r_act * rows[-1]["factor"] - rows[-1].get("billed_rate", r_prov * rows[-1]["factor"]),
                "ratio": yr, "derate": yd,
                "source": rows[-1].get("source", "PROJECTED"),
                "note": (f"Annual adjustment {rows[0]['month']:%Y-%m}..{rows[-1]['month']:%Y-%m}: FH/FC "
                         f"{yr:.2f} → adjusted rate {r_act * rows[-1]['factor']:.2f} vs rate charged "
                         f"{rows[-1].get('billed_rate', r_prov * rows[-1]['factor']):.2f} × "
                         f"{sum(r['units'] for r in rows):,.2f}"
                         + (f" ({n_proj} of {len(rows)} months projected)" if n_proj else "")
                         + " — " + ("debit to the lessee" if amount > 0 else "credit to the lessee")),
                "months_projected": n_proj,
                "adjusted_rate": r_act * rows[-1]["factor"],
                "charged_rate": rows[-1].get("billed_rate", r_prov * rows[-1]["factor"]),
            })
        return lines
