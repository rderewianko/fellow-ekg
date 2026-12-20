"""Tests for the heating rate and time-to-target estimate.

eta.py has no Home Assistant imports, so it is loaded directly by path.
"""
import importlib.util
import math
import pathlib
import sys
import unittest

_PATH = (
    pathlib.Path(__file__).resolve().parent.parent
    / "custom_components" / "fellow" / "eta.py"
)
_spec = importlib.util.spec_from_file_location("fellow_eta", _PATH)
eta = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = eta
_spec.loader.exec_module(eta)


def heat(est, start_c, rate, seconds, target, step=5, t0=0.0):
    """Feed a steady rise of `rate` °C/s, polled every `step` s."""
    t = t0
    while t <= t0 + seconds:
        est.update(t, start_c + rate * (t - t0), True, target)
        t += step
    return t


class HeatingEstimatorTest(unittest.TestCase):
    def test_no_estimate_until_enough_span(self):
        est = eta.HeatingEstimator()
        heat(est, 20, 0.5, 10, 95)
        self.assertIsNone(est.rate)
        self.assertIsNone(est.seconds_to_target)

    def test_steady_rise(self):
        est = eta.HeatingEstimator()
        heat(est, 20, 0.5, 30, 95)
        self.assertAlmostEqual(est.rate, 0.5)
        # 20 + 0.5 * 30 = 35 °C; 60 °C to go at 0.5 °C/s.
        self.assertAlmostEqual(est.seconds_to_target, 120)

    def test_window_drops_old_samples(self):
        est = eta.HeatingEstimator()
        t = heat(est, 20, 1.0, 60, 100)
        # The rate halves; after a full window only the new rate counts.
        last = 20 + 1.0 * (t - 5)
        heat(est, last, 0.5, 60, 100, t0=t)
        self.assertAlmostEqual(est.rate, 0.5)

    def test_flat_start_has_no_eta(self):
        est = eta.HeatingEstimator()
        heat(est, 20, 0.0, 30, 95)
        self.assertEqual(est.rate, 0.0)
        self.assertIsNone(est.seconds_to_target)

    def test_at_or_above_target(self):
        est = eta.HeatingEstimator()
        heat(est, 80, 0.5, 30, 95)  # ends at 95
        self.assertIsNone(est.seconds_to_target)

    def test_stops_when_not_heating(self):
        est = eta.HeatingEstimator()
        heat(est, 20, 0.5, 30, 95)
        est.update(40, 40, False, 95)
        self.assertIsNone(est.rate)
        self.assertIsNone(est.seconds_to_target)

    def test_lifted_reading_resets(self):
        est = eta.HeatingEstimator()
        heat(est, 20, 0.5, 30, 95)
        est.update(40, math.nan, True, 95)
        self.assertIsNone(est.rate)
        est.update(45, None, True, 95)
        self.assertIsNone(est.rate)


if __name__ == "__main__":
    unittest.main()
