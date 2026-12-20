"""Brew presets: named temperatures, e.g. "Green tea: 80, Pour-over: 96".

Kept in the config entry as text, in the unit the kettle is set up with.
No Home Assistant imports, so the tests can load it directly.
"""
from __future__ import annotations

import re
from typing import Dict, List, Tuple

DEFAULT_PRESETS_C = "Green tea: 80, White tea: 85, Oolong: 90, Pour-over: 96, Black tea: 100"
DEFAULT_PRESETS_F = "Green tea: 176, White tea: 185, Oolong: 194, Pour-over: 205, Black tea: 212"

_ENTRY = re.compile(r"^\s*(.+?)\s*[:=]\s*(-?\d+(?:\.\d+)?)\s*°?\s*[CF]?\s*$", re.IGNORECASE)


class PresetError(ValueError):
    """The preset text can't be read."""


def parse_presets(text: str, min_temp: float, max_temp: float) -> Dict[str, float]:
    """Parse "Name: temp" entries separated by commas or new lines.

    Raises PresetError naming the first entry that's malformed, out of range
    or a repeat.
    """
    presets: Dict[str, float] = {}
    for part in re.split(r"[,\n;]", text or ""):
        if not part.strip():
            continue
        match = _ENTRY.match(part)
        if not match:
            raise PresetError(f"Couldn't read {part.strip()!r}; use Name: temperature")
        name, temp = match.group(1), float(match.group(2))
        if not min_temp <= temp <= max_temp:
            raise PresetError(f"{name}: {temp:g} is outside {min_temp:g}–{max_temp:g}")
        if name.casefold() in (n.casefold() for n in presets):
            raise PresetError(f"{name} is listed twice")
        presets[name] = temp
    return presets


def format_presets(presets: Dict[str, float]) -> str:
    return ", ".join(f"{name}: {temp:g}" for name, temp in presets.items())


def convert_presets(text: str, to_fahrenheit: bool) -> str:
    """Convert preset text between °C and °F (when the kettle's unit changes).

    Entries that can't be read are dropped; Fahrenheit is rounded to whole
    degrees and Celsius to half degrees, the kettle's steps.
    """
    out: List[Tuple[str, float]] = []
    for part in re.split(r"[,\n;]", text or ""):
        match = _ENTRY.match(part) if part.strip() else None
        if not match:
            continue
        temp = float(match.group(2))
        if to_fahrenheit:
            temp = round(temp * 9 / 5 + 32)
        else:
            temp = round((temp - 32) * 5 / 9 * 2) / 2
        out.append((match.group(1), temp))
    return format_presets(dict(out))


def preset_for(presets: Dict[str, float], temp: float | None, tolerance: float) -> str | None:
    """The preset whose temperature is `temp`, if any."""
    if temp is None:
        return None
    for name, preset_temp in presets.items():
        if abs(preset_temp - temp) <= tolerance:
            return name
    return None
