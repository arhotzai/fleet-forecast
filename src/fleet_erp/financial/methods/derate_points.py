"""RATIO_DERATE_POINTS — bilinear table: ratio within each derate column, then derate."""

from fleet_erp.financial.base import Method, Param, register
from fleet_erp.financial.interp import lowest_derate, rate_derate_points


@register
class RatioDeratePoints(Method):
    id = "RATIO_DERATE_POINTS"
    label = "Rate by ratio and derate (grid)"
    description = ("Rate read from a grid of FH:FC ratio × derate %; values between grid "
                   "points are interpolated both ways, outside the grid the edge is used.")
    category = "RATE"
    uses_table = True
    params = [
        Param("rate_table", "Rate table", "table", required=True,
              help="Rate_Tables rows with Ratio, Derate (point) and Rate."),
        Param("default_derate", "Default derate", "number", unit="%", default=None,
              help="Used when the engine has no actual or assumed derate. Blank = lowest derate point of the table."),
        Param("default_ratio", "Default FH:FC ratio", "number", unit="FH/FC", default=None,
              help="Used when a month has no cycles and no previous ratio. Blank = lowest table ratio."),
        Param("ratio_lookup", "FH/FC ratio lookup", "choice", options=["interpolate", "bands"],
              default="interpolate",
              help="interpolate = the ratios are points, values in between are interpolated; "
                   "bands = each ratio starts a from–to band (up to the next ratio), no interpolation."),
    ]

    def compute(self, ctx):
        d = ctx.get("derate")
        if d is None:
            d = self.param(ctx, "default_derate")
        if d is None:
            d = lowest_derate(ctx["table"])
        return rate_derate_points(ctx["table"], ctx["ratio"], d, self.param(ctx, "ratio_lookup"))
