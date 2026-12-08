"""
Financial layer — method interface + registry.

Every calculation mechanism is a "puzzle piece": one file in ``financial/methods/``
that subclasses :class:`Method`, declares its parameter schema and decorates itself
with :func:`register`. ``methods()`` returns the JSON-able schema list the API/app
uses to build dropdowns and forms. Adding a method never requires editing other files:
``financial/methods/__init__.py`` auto-imports every module in that package.
"""

from __future__ import annotations

import importlib
import pkgutil
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any, ClassVar

CATEGORIES = ("RATE", "ADJUSTMENT", "EOL", "RENT")
PARAM_TYPES = ("number", "text", "date", "choice", "table", "bool")


@dataclass
class Param:
    name: str
    label: str
    type: str = "number"                 # number | text | date | choice | table | bool
    unit: str | None = None
    options: list[str] | None = None     # for type == "choice"
    default: Any = None
    required: bool = False
    help: str = ""

    def __post_init__(self):
        if self.type not in PARAM_TYPES:
            raise ValueError(f"Param {self.name}: unknown type {self.type!r}")

    def to_dict(self) -> dict:
        return asdict(self)


class Method(ABC):
    """Base class for every financial mechanism.

    RATE methods: ``compute(ctx)`` returns the *base* rate (in Rate_Start_Date money,
    before escalation) for one month. ``ctx`` is a dict with at least
    ``rate`` (flat rate from the row), ``table`` (list of rate-table rows, lower-case keys
    ratio/derate/derate_to/rate), ``ratio``, ``derate`` and ``params`` (dict).

    ADJUSTMENT / EOL / RENT methods: ``compute(ctx)`` returns a list of cash-flow line
    dicts (see ``engine.LINE_COLUMNS``).
    """

    id: ClassVar[str] = ""
    label: ClassVar[str] = ""
    description: ClassVar[str] = ""
    category: ClassVar[str] = "RATE"
    params: ClassVar[list[Param]] = []
    uses_table: ClassVar[bool] = False   # needs a Rate_Table_ID

    @abstractmethod
    def compute(self, ctx: dict) -> Any:
        ...

    # helpers ---------------------------------------------------------------
    def param(self, ctx: dict, name: str):
        """Value of a method parameter from ctx['params'], else the declared default."""
        p = (ctx.get("params") or {})
        if name in p and p[name] is not None:
            return p[name]
        for d in self.params:
            if d.name == name:
                return d.default
        return None

    @classmethod
    def schema(cls) -> dict:
        return {
            "id": cls.id, "label": cls.label, "description": cls.description,
            "category": cls.category, "uses_table": cls.uses_table,
            "params": [p.to_dict() for p in cls.params],
        }


_REGISTRY: dict[str, type[Method]] = {}
_DISCOVERED = False


def register(cls: type[Method]) -> type[Method]:
    """Class decorator: add a Method subclass to the registry (by its ``id``)."""
    if not cls.id:
        raise ValueError(f"{cls.__name__} has no id")
    if cls.category not in CATEGORIES:
        raise ValueError(f"{cls.id}: unknown category {cls.category!r}")
    _REGISTRY[cls.id.upper()] = cls
    return cls


def discover() -> None:
    """Import every module in ``fleet_erp.financial.methods`` (idempotent)."""
    global _DISCOVERED
    if _DISCOVERED:
        return
    pkg = importlib.import_module("fleet_erp.financial.methods")
    for m in pkgutil.iter_modules(pkg.__path__):
        if not m.name.startswith("_"):
            importlib.import_module(f"{pkg.__name__}.{m.name}")
    _DISCOVERED = True


def get(method_id: str | None) -> Method | None:
    """Instance of the registered method, or None if unknown/blank."""
    discover()
    if not method_id:
        return None
    cls = _REGISTRY.get(str(method_id).strip().upper())
    return cls() if cls else None


def methods(category: str | None = None) -> list[dict]:
    """JSON-able schema list of every registered method (optionally one category)."""
    discover()
    out = [c.schema() for c in _REGISTRY.values()]
    if category:
        out = [m for m in out if m["category"] == category.upper()]
    return sorted(out, key=lambda m: (CATEGORIES.index(m["category"]), m["id"]))
