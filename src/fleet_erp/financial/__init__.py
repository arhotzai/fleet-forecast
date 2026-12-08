"""Fleet Forecast financial layer (lease MR / EOL / rent cash flows).

Idle by default: with no ``Leases`` sheet nothing is computed and nothing raises.
"""

from fleet_erp.financial.base import Method, Param, get, methods, register  # noqa: F401
