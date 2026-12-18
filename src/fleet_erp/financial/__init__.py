"""Fleet Forecast financial layer (lease MR / EOL / rent cash flows).

Idle by default: with no ``Leases`` sheet nothing is computed and nothing raises.
"""

from fleet_erp.financial import base as _base

# Import the method modules first: the first import of the ``methods`` sub-package binds the name
# ``methods`` on this package; the function below must win (``fin.methods()`` in the API).
_base.discover()

from fleet_erp.financial.base import Method, Param, get, methods, register  # noqa: E402,F401
