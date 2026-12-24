"""Tests for the Boil started / Water ready device trigger events.

events.py imports rise.py relatively, so both are loaded into a stand-in
package rather than importing `fellow` (whose __init__ needs homeassistant).
"""
import importlib.util
import pathlib
import sys
import types
import unittest

_DIR = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "fellow"
_pkg = types.ModuleType("fellow_events_pkg")
_pkg.__path__ = [str(_DIR)]
sys.modules[_pkg.__name__] = _pkg
for _name in ("rise", "events"):
    _spec = importlib.util.spec_from_file_location(
        f"{_pkg.__name__}.{_name}", _DIR / f"{_name}.py")
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules[_spec.name] = _mod
    _spec.loader.exec_module(_mod)
events = sys.modules[f"{_pkg.__name__}.events"]

STARTED = events.BOIL_STARTED
READY = events.WATER_READY


def run(modes, tracker=None):
    tracker = tracker or events.BoilCycleTracker()
    return [e for mode in modes for e in tracker.update(mode)]


class BoilCycleTest(unittest.TestCase):
    def test_normal_boil(self):
        modes = ["S_Off", "S_StartupToTempr", "S_Heat", "S_Heat", "S_Hold",
                 "S_Hold", "S_HeatOff"]
        self.assertEqual(run(modes), [STARTED, READY])

    def test_screen_suffix(self):
        modes = ["S_Off", "S_Heat+tset", "S_Heat+menu", "S_Hold+menu"]
        self.assertEqual(run(modes), [STARTED, READY])

    def test_pour_mid_hold_is_same_boil(self):
        modes = ["S_Off", "S_Heat", "S_Hold", "S_Standby", "S_Heat", "S_Hold",
                 "S_Off"]
        self.assertEqual(run(modes), [STARTED, READY])

    def test_second_boil_fires_again(self):
        modes = ["S_Off", "S_Heat", "S_Hold", "S_HeatOff", "S_Heat", "S_Hold"]
        self.assertEqual(run(modes), [STARTED, READY, STARTED, READY])

    def test_stopped_before_ready(self):
        modes = ["S_Off", "S_Heat", "S_Off", "S_Heat", "S_Hold"]
        self.assertEqual(run(modes), [STARTED, STARTED, READY])

    def test_missed_boil_counts_at_hold(self):
        self.assertEqual(run(["S_Off", "S_Hold"]), [STARTED, READY])

    def test_already_running_at_startup(self):
        self.assertEqual(run(["S_Heat", "S_Hold"]), [READY])
        self.assertEqual(run(["S_Hold", "S_Hold", "S_Off"]), [])

    def test_heatoff_is_not_heating(self):
        self.assertEqual(run(["S_Off", "S_HeatOff", "S_Off"]), [])


if __name__ == "__main__":
    unittest.main()
