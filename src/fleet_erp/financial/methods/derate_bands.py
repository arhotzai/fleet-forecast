"""RATIO_DERATE_BANDS — pick the derate band, then interpolate the ratio inside it."""

from fleet_erp.financial.base import Method, Param, register
from fleet_erp.financial.interp import lowest_derate, rate_derate_bands


@register
class RatioDerateBands(Method):
    id = "RATIO_DERATE_BANDS"
    label = "Rate by ratio, derate bands"
    description = ("Engine take-off derate falls in a band (e.g. 10–15 %); within that band "
                   "the rate follows the FH:FC ratio.")
    category = "RATE"
    uses_table = True
    params = [
        Param("rate_table", "Rate table", "table", required=True,
              help="Rate_Tables rows with Ratio, Derate (band from), Derate_To (band to), Rate."),
        Param("default_derate", "Default derate", "number", unit="%", default=None,
              help="Used when the engine has no actual or assumed derate. Blank = lowest band of the table."),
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
        return rate_derate_bands(ctx["table"], ctx["ratio"], d, self.param(ctx, "ratio_lookup"))
