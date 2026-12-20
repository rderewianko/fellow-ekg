"""Diagnostics download for a kettle (Settings → Devices → ⋮ → Download diagnostics)."""
from __future__ import annotations

import re
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

REDACTED = "**REDACTED**"
TO_REDACT = {"host"}
# Settings whose names suggest a network or identity value: Wi-Fi name and
# password, addresses, device names. Redacted whatever the firmware calls them.
_SENSITIVE_SETTING = re.compile(
    r"ssid|pass|pwd|psk|key|token|secret|mac|addr|ip|host|name|wifi|serial",
    re.IGNORECASE,
)


# IPv4 and MAC addresses, in case the firmware prints one in `state`.
_ADDRESS = re.compile(
    r"\b(?:\d{1,3}\.){3}\d{1,3}\b|\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b"
)


def _redact_text(text: str) -> str:
    return _ADDRESS.sub(REDACTED, text or "")


def _redact_settings(settings: dict[str, str]) -> dict[str, str]:
    return {
        key: REDACTED if _SENSITIVE_SETTING.search(key) else _redact_text(value)
        for key, value in settings.items()
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """What the integration knows about the kettle, with addresses removed."""
    coordinator = entry.runtime_data
    state = (coordinator.data or {}).get("state")
    targets = coordinator.targets
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "last_poll": coordinator.last_poll,
            "update_interval_s": (
                coordinator.update_interval.total_seconds()
                if coordinator.update_interval
                else None
            ),
            "consecutive_failures": coordinator._consecutive_transient_failures,  # pylint: disable=protected-access
            "reachable": coordinator.reachable,
            "temp_method": coordinator.client.temp_method,
        },
        "state": None
        if state is None
        else {
            "mode": state.mode,
            "screen": state.screen_name,
            "current_temp_c": state.current_temp_c,
            "set_temp_c": state.set_temp_c,
            "units": state.units,
            "clock": state.clock,
            "heating_flag": state.heating,
            "warming_flag": state.warming,
            "raw": _redact_text(state.raw),
        },
        "settings": _redact_settings(coordinator.settings),
        "targets": targets.as_dict(),
        "hold": {
            "minutes": coordinator.hold_minutes,
            "ends_at": coordinator.hold_timer.ends_at(coordinator.hold_minutes),
        },
        "dock": {
            "lifted": coordinator.dock.lifted,
            "last_lifted": coordinator.dock.last_lifted,
            "last_set_down": coordinator.dock.last_set_down,
        },
        "heating": {
            "rate_c_per_s": coordinator.heating.rate,
            "seconds_to_target": coordinator.heating.seconds_to_target,
        },
        "rapid_rise": {
            "threshold": coordinator.rise_detector.threshold,
            "rate": coordinator.rise_detector.rate,
            "triggered": coordinator.rise_detector.triggered,
            "triggered_rate": coordinator.rise_detector.triggered_rate,
            "auto_stop": coordinator.rise_auto_stop,
            "stop_status": coordinator.auto_stop.status,
            "stop_attempts": coordinator.auto_stop.attempts,
        },
        "sync_clock": coordinator.sync_clock,
    }
