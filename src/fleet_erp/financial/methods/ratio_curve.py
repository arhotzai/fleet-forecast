"""RATIO_CURVE — rate looked up from the month's FH:FC ratio (1-D table)."""

from fleet_erp.financial.base import Method, Param, register
from fleet_erp.financial.interp import rate_ratio_curve


@register
class RatioCurve(Method):
    id = "RATIO_CURVE"
    label = "Rate by FH:FC ratio"
    description = ("Rate depends on how long the flights are (flight hours per cycle). "
                   "Read from a table; between points it is interpolated, outside it the "
                   "nearest point is used.")
    category = "RATE"
    uses_table = True
    params = [
        Param("rate_table", "Rate table", "table", required=True,
              help="Rate_Tables rows with Ratio and Rate (Derate left blank)."),
        Param("default_ratio", "Default FH:FC ratio", "number", unit="FH/FC", default=None,
              help="Used when a month has no cycles and no previous ratio. Blank = lowest table ratio."),
        Param("ratio_lookup", "FH/FC ratio lookup", "choice", options=["interpolate", "bands"],
              default="interpolate",
              help="interpolate = the ratios are points, values in between are interpolated; "
                   "bands = each ratio starts a from–to band (up to the next ratio), no interpolation."),
    ]

    def compute(self, ctx):
        return rate_ratio_curve(ctx["table"], ctx["ratio"], self.param(ctx, "ratio_lookup"))
