"""Kettle events for device triggers: boil started, water ready, lift, set down.

No Home Assistant imports, so the tests can load it directly.
"""
from __future__ import annotations

from typing import List, Optional

from .rise import is_heating_mode, is_holding_mode

# Device trigger types, also the `type` of each EVENT_FELLOW.
LIFTED_OFF_BASE = "lifted_off_base"
PLACED_ON_BASE = "placed_on_base"
BOIL_STARTED = "boil_started"
WATER_READY = "water_ready"
RAPID_RISE = "rapid_rise"

TRIGGER_TYPES = (
    BOIL_STARTED,
    WATER_READY,
    LIFTED_OFF_BASE,
    PLACED_ON_BASE,
    RAPID_RISE,
)

# A heat cycle is over once the kettle reports one of these.
CYCLE_OVER_MODES = ("S_Off", "S_HeatOff")


class BoilCycleTracker:
    """Turn the polled mode into one Boil started and one Water ready per boil.

    Lifting the kettle to pour mid-hold, then setting it down, makes it
    reheat and hold again; that's the same boil, so it doesn't fire again.
    A cycle ends when the kettle reports Off or the hold runs out.
    """

    def __init__(self) -> None:
        self._in_cycle = False
        self._ready = False
        self._seen = False

    def update(self, mode: Optional[str]) -> List[str]:
        """Record a poll's mode; return the events it caused."""
        first = not self._seen
        self._seen = True
        if first:
            # Already mid-boil or holding when Home Assistant started: that
            # boil's start (and, if holding, its end) was missed, not new.
            self._in_cycle = is_heating_mode(mode) or is_holding_mode(mode)
            self._ready = is_holding_mode(mode)
            return []
        if mode in CYCLE_OVER_MODES:
            self._in_cycle = False
            self._ready = False
            return []
        events: List[str] = []
        if is_heating_mode(mode) and not self._in_cycle:
            self._in_cycle = True
            self._ready = False
            events.append(BOIL_STARTED)
        if is_holding_mode(mode) and not self._ready:
            # A hold only follows a boil; if the boil was too short to see,
            # count it now.
            if not self._in_cycle:
                self._in_cycle = True
                events.append(BOIL_STARTED)
            self._ready = True
            events.append(WATER_READY)
        return events
