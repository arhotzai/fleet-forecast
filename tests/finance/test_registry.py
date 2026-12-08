import importlib
import os
import sys
import textwrap

from fleet_erp.financial import base


def test_builtin_methods_registered():
    ids = {m["id"]: m for m in base.methods()}
    for mid in ("FLAT", "RATIO_CURVE", "RATIO_DERATE_BANDS", "RATIO_DERATE_POINTS"):
        assert ids[mid]["category"] == "RATE"
        assert ids[mid]["label"] and ids[mid]["description"]
    assert ids["ANNUAL_TRUE_UP"]["category"] == "ADJUSTMENT"
    p = ids["RATIO_DERATE_POINTS"]["params"]
    assert {"name", "label", "type", "unit", "options", "default", "required", "help"} <= set(p[0])
    assert base.methods("adjustment")[0]["id"] == "ANNUAL_TRUE_UP"
    assert base.get("flat").compute({"rate": 250.0}) == 250.0
    assert base.get("NOPE") is None and base.get(None) is None


def test_drop_in_file_auto_registers(tmp_path):
    """A new file in financial/methods/ registers itself without touching anything else."""
    pkg = importlib.import_module("fleet_erp.financial.methods")
    path = os.path.join(pkg.__path__[0], "_zz_test_dropin.py".lstrip("_"))
    src = textwrap.dedent('''
        from fleet_erp.financial.base import Method, Param, register

        @register
        class DropIn(Method):
            id = "ZZ_TEST_DROPIN"
            label = "Test"
            description = "test"
            category = "RATE"
            params = [Param("x", "X")]
            def compute(self, ctx):
                return 1.0
    ''')
    try:
        with open(path, "w") as fh:
            fh.write(src)
        base._DISCOVERED = False
        assert "ZZ_TEST_DROPIN" in {m["id"] for m in base.methods()}
    finally:
        os.remove(path)
        base._REGISTRY.pop("ZZ_TEST_DROPIN", None)
        sys.modules.pop("fleet_erp.financial.methods.zz_test_dropin", None)
        base._DISCOVERED = False
