"""Tests for the Energy Saving plan.

energy.py imports settings.py relatively, so both are loaded into a
stand-in package rather than importing `fellow`.
"""
import importlib.util
import pathlib
import sys
import types
import unittest

_DIR = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "fellow"
_pkg = types.ModuleType("fellow_energy_pkg")
_pkg.__path__ = [str(_DIR)]
sys.modules[_pkg.__name__] = _pkg
for _name in ("settings", "energy"):
    _spec = importlib.util.spec_from_file_location(
        f"{_pkg.__name__}.{_name}", _DIR / f"{_name}.py")
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules[_spec.name] = _mod
    _spec.loader.exec_module(_mod)
energy = sys.modules[f"{_pkg.__name__}.energy"]


class EnergySavingTest(unittest.TestCase):
    def test_on_changes_and_remembers(self):
        remembered, writes = energy.plan_on({"clockmode": "2", "hold": "60", "boil": "1"})
        self.assertEqual(remembered, {"clockmode": 2, "hold": 60, "boil": 1})
        self.assertEqual(writes, [("clockmode", 0), ("hold", 15), ("boil", 0)])

    def test_on_leaves_already_saving(self):
        remembered, writes = energy.plan_on({"clockmode": "0", "hold": "15", "boil": "0"})
        self.assertEqual((remembered, writes), ({}, []))

    def test_on_skips_missing(self):
        remembered, writes = energy.plan_on({"hold": "30"})
        self.assertEqual(writes, [("hold", 15)])

    def test_off_restores(self):
        writes = energy.plan_off({"clockmode": 2, "hold": 60, "boil": 1},
                                 {"clockmode": "0", "hold": "15", "boil": "0"})
        self.assertEqual(writes, [("clockmode", 2), ("hold", 60), ("boil", 1)])

    def test_off_keeps_user_changes(self):
        writes = energy.plan_off({"clockmode": 2, "hold": 60},
                                 {"clockmode": "1", "hold": "15"})
        self.assertEqual(writes, [("hold", 60)])


if __name__ == "__main__":
    unittest.main()
