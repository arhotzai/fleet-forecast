"""FLAT — one fixed rate per basis unit (FH, FC, month or APU hour)."""

from fleet_erp.financial.base import Method, Param, register


@register
class Flat(Method):
    id = "FLAT"
    label = "Flat rate"
    description = "The same rate for every flight hour, cycle or month, whatever the utilisation."
    category = "RATE"
    params = [
        Param("rate", "Rate", "number", unit="per basis unit", required=True,
              help="Quoted rate in Rate_Start_Date money (the Lease_Events Rate column)."),
    ]

    def compute(self, ctx):
        r = ctx.get("rate")
        if r is None:
            r = self.param(ctx, "rate")
        if r is None:
            raise ValueError("FLAT needs a Rate")
        return float(r)
