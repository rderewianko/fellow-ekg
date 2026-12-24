"""Tests for parsing the kettle's settings and the clock sync check.

settings.py has no Home Assistant imports, so it is loaded directly by path.
"""
import importlib.util
import pathlib
import sys
import unittest

_PATH = (
    pathlib.Path(__file__).resolve().parent.parent
    / "custom_components" / "fellow" / "settings.py"
)
_spec = importlib.util.spec_from_file_location("fellow_settings", _PATH)
settings = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = settings
_spec.loader.exec_module(settings)

PRTSETTINGS = """<html><body><pre>
st: units=1
st: hold=15
st: boil=0
st: chime=1
st: clockmode=2
st: altitude=1000 ft
st: language=3
st: guide=0
</pre></body></html>"""


class ParseSettingsTest(unittest.TestCase):
    def setUp(self):
        self.st = settings.parse_settings(PRTSETTINGS)

    def test_parses_each_line(self):
        self.assertEqual(self.st["hold"], "15")
        self.assertEqual(self.st["altitude"], "1000 ft")
        self.assertEqual(len(self.st), 8)

    def test_html_wrapper_not_in_values(self):
        self.assertEqual(settings.parse_settings("st: guide=0</pre>"), {"guide": "0"})

    def test_empty(self):
        self.assertEqual(settings.parse_settings(""), {})
        self.assertEqual(settings.parse_settings(None), {})

    def test_int_and_bool(self):
        self.assertEqual(settings.get_int(self.st, "hold"), 15)
        self.assertIs(settings.get_bool(self.st, "chime"), True)
        self.assertIs(settings.get_bool(self.st, "boil"), False)
        self.assertIsNone(settings.get_int(self.st, "missing"))
        self.assertIsNone(settings.get_bool({"chime": "x"}, "chime"))

    def test_options(self):
        self.assertEqual(
            settings.get_option(self.st, "clockmode", settings.CLOCK_MODES), "analog")
        self.assertEqual(
            settings.get_option(self.st, "language", settings.LANGUAGES), "zh_hans")
        self.assertIsNone(
            settings.get_option({"clockmode": "9"}, "clockmode", settings.CLOCK_MODES))
        self.assertEqual(settings.option_index(settings.CLOCK_MODES, "digital"), 1)
        with self.assertRaises(ValueError):
            settings.option_index(settings.CLOCK_MODES, "sundial")


class AltitudeTest(unittest.TestCase):
    def test_feet_converted(self):
        self.assertEqual(settings.get_altitude_m({"altitude": "1000 ft"}), 305)

    def test_meters(self):
        self.assertEqual(settings.get_altitude_m({"altitude": "100 m"}), 100)
        self.assertEqual(settings.get_altitude_m({"altitude": "250"}), 250)

    def test_missing(self):
        self.assertIsNone(settings.get_altitude_m({}))
        self.assertIsNone(settings.get_altitude_m({"altitude": "n/a"}))


class ClockTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(settings.parse_clock("07:05"), 425)
        self.assertEqual(settings.parse_clock("7:05"), 425)
        self.assertIsNone(settings.parse_clock("25:00"))
        self.assertIsNone(settings.parse_clock(None))

    def test_in_sync(self):
        self.assertFalse(settings.clock_needs_sync("07:05", 7, 5))
        self.assertFalse(settings.clock_needs_sync("07:05", 7, 6))

    def test_drift(self):
        self.assertTrue(settings.clock_needs_sync("07:05", 7, 7))
        self.assertTrue(settings.clock_needs_sync("08:05", 7, 5))  # DST change

    def test_across_midnight(self):
        self.assertEqual(settings.clock_drift_minutes("23:59", 0, 0), 1)
        self.assertFalse(settings.clock_needs_sync("23:59", 0, 0))

    def test_unreadable_clock_needs_sync(self):
        self.assertTrue(settings.clock_needs_sync("", 7, 5))


class ScheduleTest(unittest.TestCase):
    def test_encoded_time(self):
        self.assertEqual(settings.get_schedule_time({"schtime": str((7 << 8) | 30)}), (7, 30))
        self.assertEqual(settings.encode_schedule_time(7, 30), (7 << 8) | 30)

    def test_clock_time(self):
        self.assertEqual(settings.get_schedule_time({"schtime": "06:45"}), (6, 45))

    def test_bad_time(self):
        self.assertIsNone(settings.get_schedule_time({}))
        self.assertIsNone(settings.get_schedule_time({"schtime": str((25 << 8) | 0)}))
        with self.assertRaises(ValueError):
            settings.encode_schedule_time(24, 0)

    def test_temperature(self):
        self.assertEqual(settings.get_schedule_temp_c({"schtempr": "212"}), 100)
        self.assertEqual(settings.get_schedule_temp_c({"schtempr": "205"}), 96.1)
        self.assertIsNone(settings.get_schedule_temp_c({"schtempr": "0"}))
        self.assertEqual(settings.c_to_whole_f(96), 205)

    def test_space_separated_lines(self):
        self.assertEqual(settings.parse_settings("st: schedon 2\nst: hold=15"),
                         {"schedon": "2", "hold": "15"})


class FirmwareAndMutedTest(unittest.TestCase):
    def test_firmware(self):
        self.assertEqual(settings.parse_firmware_version("Current version: 1.1.76SSP\n"), "1.1.76SSP")
        self.assertEqual(settings.parse_firmware_version("fw version 1.2.26 cli"), "1.2.26")
        self.assertIsNone(settings.parse_firmware_version("nothing"))

    def test_muted(self):
        form = '<html><head><title>CLI</title></head><body><form>CLI Command <input name="cmd"></form></body></html>'
        self.assertTrue(settings.cli_output_missing(form))
        self.assertFalse(settings.cli_output_missing(form.replace("</body>", "mode=S_Off</body>")))
        self.assertFalse(settings.cli_output_missing("mode=S_Off"))
        self.assertFalse(settings.cli_output_missing(""))


if __name__ == "__main__":
    unittest.main()
