"""The kettle's saved settings, as `prtsettings` reports them.

`prtsettings` prints one `st: key=value` line per setting, e.g.
`st: hold=15`, `st: clockmode=1`, `st: altitude=100 m` (some firmware
prints `st: key value` instead). Firmware that lacks
a setting simply has no line for it, so each entity built on a setting is
unavailable on that firmware rather than guessing a value.

No Home Assistant imports, so the tests can load it directly.
"""
from __future__ import annotations

import re
from typing import Dict, Mapping, Optional, Tuple

_SETTING_RE = re.compile(r"\bst:\s*([A-Za-z_]\w*)(?:\s*=\s*|\s+)([^\r\n<]*)")

# Setting keys
HOLD = "hold"
CLOCK_MODE = "clockmode"
PRE_BOIL = "boil"
CHIME = "chime"
ALTITUDE = "altitude"
LANGUAGE = "language"
SCHEDULE_MODE = "schedon"
SCHEDULE_REPEAT = "Repeat_sched"
SCHEDULE_TIME = "schtime"
SCHEDULE_TEMP_F = "schtempr"

# Schedule: the kettle's schedon values. A daily schedule also sets
# Repeat_sched to 1.
SCHEDULE_MODES = {0: "off", 1: "once", 2: "daily"}

# Clock display: the kettle's clockmode values.
CLOCK_MODES = {0: "off", 1: "digital", 2: "analog"}

# Display languages, by the kettle's language index.
LANGUAGES = {
    0: "en",
    1: "fr",
    2: "es",
    3: "zh_hans",
    4: "zh_hant",
    5: "ko",
    6: "ja",
}

FEET_PER_METER = 3.28084
MIN_ALTITUDE_M = 0
MAX_ALTITUDE_M = 5000
ALTITUDE_STEP_M = 10

# Correct the kettle's clock once it's this far off. Smaller drifts are
# left alone: the kettle shows minutes only, and a write on every check
# would churn the display.
CLOCK_DRIFT_MINUTES = 2


def parse_settings(text: str) -> Dict[str, str]:
    """Every `st: key=value` line of a prtsettings response."""
    return {key: value.strip() for key, value in _SETTING_RE.findall(text or "")}


def get_int(settings: Mapping[str, str], key: str) -> Optional[int]:
    """A setting as an integer, or None if missing or not a number."""
    match = re.match(r"-?\d+", settings.get(key, ""))
    return int(match.group(0)) if match else None


def get_bool(settings: Mapping[str, str], key: str) -> Optional[bool]:
    value = get_int(settings, key)
    return None if value is None else value != 0


def get_altitude_m(settings: Mapping[str, str]) -> Optional[float]:
    """Altitude in meters; the kettle reports `m` or `ft`, whichever was set last."""
    match = re.match(
        r"(-?\d+(?:\.\d+)?)\s*(m|ft)?\b", settings.get(ALTITUDE, ""), re.IGNORECASE
    )
    if not match:
        return None
    value = float(match.group(1))
    if (match.group(2) or "m").lower() == "ft":
        return round(value / FEET_PER_METER)
    return value


def get_option(settings: Mapping[str, str], key: str,
               options: Mapping[int, str]) -> Optional[str]:
    """A numbered setting mapped to its option name, e.g. clockmode 1 -> digital."""
    return options.get(get_int(settings, key))


def option_index(options: Mapping[int, str], name: str) -> int:
    for index, option in options.items():
        if option == name:
            return index
    raise ValueError(f"Unknown option {name!r}")


def parse_clock(clock: Optional[str]) -> Optional[int]:
    """Minutes past midnight of an `HH:MM` clock, or None."""
    match = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", clock or "")
    if not match:
        return None
    hours, minutes = int(match.group(1)), int(match.group(2))
    if hours > 23 or minutes > 59:
        return None
    return hours * 60 + minutes


def clock_drift_minutes(kettle_clock: Optional[str], hour: int, minute: int) -> Optional[int]:
    """How far the kettle's clock is from hour:minute, either way, across midnight."""
    kettle = parse_clock(kettle_clock)
    if kettle is None:
        return None
    diff = abs(kettle - (hour * 60 + minute)) % (24 * 60)
    return min(diff, 24 * 60 - diff)


def clock_needs_sync(kettle_clock: Optional[str], hour: int, minute: int) -> bool:
    """Whether the kettle's clock is far enough off to correct.

    An unreadable clock counts as off: the kettle shows 00:00 until it's set.
    """
    drift = clock_drift_minutes(kettle_clock, hour, minute)
    return drift is None or drift >= CLOCK_DRIFT_MINUTES


def get_schedule_time(settings: Mapping[str, str]) -> Optional[Tuple[int, int]]:
    """The scheduled (hour, minute).

    The kettle stores it as (hour << 8) | minute; some firmware prints HH:MM.
    """
    value = settings.get(SCHEDULE_TIME, "")
    match = re.match(r"(\d{1,2}):(\d{2})", value)
    if match:
        hour, minute = int(match.group(1)), int(match.group(2))
    else:
        encoded = get_int(settings, SCHEDULE_TIME)
        if encoded is None:
            return None
        hour, minute = encoded >> 8, encoded & 0xFF
    if hour > 23 or minute > 59:
        return None
    return hour, minute


def encode_schedule_time(hour: int, minute: int) -> int:
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"Invalid time {hour}:{minute}")
    return (hour << 8) | minute


def get_schedule_temp_c(settings: Mapping[str, str]) -> Optional[float]:
    """The scheduled temperature in °C; the kettle stores whole °F."""
    temp_f = get_int(settings, SCHEDULE_TEMP_F)
    if temp_f is None or not 32 < temp_f <= 250:
        return None
    return round((temp_f - 32) * 5 / 9, 1)


def c_to_whole_f(celsius: float) -> int:
    return round(celsius * 9 / 5 + 32)


def cli_output_missing(body: Optional[str]) -> bool:
    """True when the CLI answered with only its input form and no output.

    Firmware 1.2.x mutes the CLI this way; nothing this integration reads
    comes back.
    """
    if not body or "CLI Command" not in body:
        return False
    rest = re.sub(r"<(form|head|script|style)\b.*?</\1>", "", body,
                  flags=re.DOTALL | re.IGNORECASE)
    rest = re.sub(r"<[^>]+>", "", rest)
    return not rest.strip()


def parse_firmware_version(body: Optional[str]) -> Optional[str]:
    """The firmware version from `fwinfo`, e.g. 1.1.76SSP."""
    for pattern in (r"Current version:\s*([^\s<]+)", r"fw version\s+([^\s<]+)"):
        match = re.search(pattern, body or "", re.IGNORECASE)
        if match:
            return match.group(1)
    return None
