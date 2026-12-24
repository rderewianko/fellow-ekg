"""Tests for brew preset parsing and unit conversion.

presets.py has no Home Assistant imports, so it is loaded directly by path.
"""
import importlib.util
import pathlib
import sys
import unittest

_PATH = (
    pathlib.Path(__file__).resolve().parent.parent
    / "custom_components" / "fellow" / "presets.py"
)
_spec = importlib.util.spec_from_file_location("fellow_presets", _PATH)
presets = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = presets
_spec.loader.exec_module(presets)


class ParsePresetsTest(unittest.TestCase):
    def test_defaults_parse(self):
        c = presets.parse_presets(presets.DEFAULT_PRESETS_C, 40, 100)
        f = presets.parse_presets(presets.DEFAULT_PRESETS_F, 104, 212)
        self.assertEqual(list(c), list(f))
        self.assertEqual(c["Pour-over"], 96)

    def test_separators_and_units(self):
        text = "Green tea: 80°C\nOolong = 90; Pour-over:96.5 C"
        self.assertEqual(presets.parse_presets(text, 40, 100),
                         {"Green tea": 80, "Oolong": 90, "Pour-over": 96.5})

    def test_empty(self):
        self.assertEqual(presets.parse_presets("", 40, 100), {})
        self.assertEqual(presets.parse_presets(" , \n", 40, 100), {})

    def test_errors(self):
        for text in ("Green tea", "Tea: hot", "Cold: 20", "A: 80, a: 85"):
            with self.subTest(text=text), self.assertRaises(presets.PresetError):
                presets.parse_presets(text, 40, 100)

    def test_convert_round_trip(self):
        f = presets.convert_presets(presets.DEFAULT_PRESETS_C, True)
        self.assertEqual(presets.parse_presets(f, 104, 212)["Pour-over"], 205)
        c = presets.convert_presets(f, False)
        self.assertEqual(presets.parse_presets(c, 40, 100)["Pour-over"], 96)

    def test_convert_drops_unreadable(self):
        self.assertEqual(presets.convert_presets("Tea: 80, junk", True), "Tea: 176")

    def test_preset_for(self):
        p = {"Green": 80.0, "Black": 100.0}
        self.assertEqual(presets.preset_for(p, 80.1, 0.25), "Green")
        self.assertIsNone(presets.preset_for(p, 81, 0.25))
        self.assertIsNone(presets.preset_for(p, None, 0.25))


if __name__ == "__main__":
    unittest.main()
