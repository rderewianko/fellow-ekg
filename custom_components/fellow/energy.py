"""Energy Saving: clock display off, hold at most 15 min, pre-boil off.

Turning it on remembers the settings it changes; turning it off puts them
back, except any the user changed while it was on.
No Home Assistant imports, so the tests can load it directly.
"""
from __future__ import annotations

from typing import Dict, List, Mapping, Optional, Tuple

from . import settings as ks

MAX_HOLD_MINUTES = 15

# (setting, value while saving energy)
SAVING_VALUES: Tuple[Tuple[str, int], ...] = (
    (ks.CLOCK_MODE, 0),
    (ks.HOLD, MAX_HOLD_MINUTES),
    (ks.PRE_BOIL, 0),
)


def plan_on(current: Mapping[str, str]) -> Tuple[Dict[str, int], List[Tuple[str, int]]]:
    """What to remember and what to write when turning Energy Saving on.

    Returns (remembered {setting: previous value}, writes [(setting, value)]).
    A setting already at its saving value (or a hold already 15 min or
    shorter) is left alone and not remembered. A setting the firmware
    doesn't report is skipped.
    """
    remembered: Dict[str, int] = {}
    writes: List[Tuple[str, int]] = []
    for key, saving in SAVING_VALUES:
        value = ks.get_int(current, key)
        if value is None:
            continue
        if key == ks.HOLD and value <= saving:
            continue
        if value == saving:
            continue
        remembered[key] = value
        writes.append((key, saving))
    return remembered, writes


def plan_off(remembered: Mapping[str, int],
             current: Mapping[str, str]) -> List[Tuple[str, int]]:
    """What to write to put the remembered settings back.

    Only settings still at their energy-saving value are restored: one the
    user changed in the meantime stays as they set it.
    """
    saving = dict(SAVING_VALUES)
    writes: List[Tuple[str, int]] = []
    for key, previous in remembered.items():
        value: Optional[int] = ks.get_int(current, key)
        if value is not None and value == saving.get(key):
            writes.append((key, previous))
    return writes
