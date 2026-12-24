"""Water heater platform for Stagg EKG integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.components.water_heater import (
    WaterHeaterEntity,
    WaterHeaterEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature, STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_platform
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import AddConfigEntryEntitiesCallback, StaggEKGDataUpdateCoordinator
from .const import device_info, CONF_TEMPERATURE_UNIT, UNIT_CELSIUS, UNIT_FAHRENHEIT
from .kettle import SOUNDS
from .rise import base_mode
from .switch import KEEP_WARM_HINT

_LOGGER = logging.getLogger(__name__)

# Temperature bounds (Celsius)
MIN_TEMP_C = 40
MAX_TEMP_C = 100

# Temperature bounds (Fahrenheit)
MIN_TEMP_F = 104
MAX_TEMP_F = 212

# Operation modes
OPERATION_MODE_OFF = "off"
OPERATION_MODE_HEAT = "heat"
OPERATION_MODE_WARM = "warm"

SERVICE_HEAT_TO = "heat_to"
SERVICE_PLAY_SOUND = "play_sound"
ATTR_TEMPERATURE = "temperature"
ATTR_PRESET = "preset"
ATTR_SOUND = "sound"

# Home Assistant renamed the water heater temperature API to native_* (the old
# names stop working in 2027.11). Older releases only read the old
# names, so alias them there.
_HAS_NATIVE_API = hasattr(WaterHeaterEntity, "native_current_temperature")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Stagg EKG water heater."""
    coordinator: StaggEKGDataUpdateCoordinator = entry.runtime_data

    async_add_entities([StaggEKGWaterHeater(coordinator, entry)])

    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
        SERVICE_HEAT_TO,
        {
            vol.Exclusive(ATTR_TEMPERATURE, "what"): vol.Coerce(float),
            vol.Exclusive(ATTR_PRESET, "what"): str,
        },
        "async_heat_to",
    )
    platform.async_register_entity_service(
        SERVICE_PLAY_SOUND,
        {vol.Required(ATTR_SOUND): vol.In(SOUNDS)},
        "async_play_sound",
    )


class StaggEKGWaterHeater(CoordinatorEntity, WaterHeaterEntity):
    """Representation of a Stagg EKG kettle as a water heater."""

    _attr_translation_key = "kettle"
    _attr_supported_features = (
        WaterHeaterEntityFeature.TARGET_TEMPERATURE
        | WaterHeaterEntityFeature.ON_OFF
        | WaterHeaterEntityFeature.OPERATION_MODE
    )
    _attr_operation_list = [OPERATION_MODE_OFF, OPERATION_MODE_HEAT, OPERATION_MODE_WARM]
    _unrecorded_attributes = frozenset(
        {"kettle_mode", "time_to_target", "hold_ends", "brew_presets"}
    )

    def __init__(
        self, coordinator: StaggEKGDataUpdateCoordinator, entry: ConfigEntry
    ) -> None:
        """Initialize the water heater."""
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_water_heater"
        self._attr_has_entity_name = True

        # Set temperature unit based on configuration
        configured_unit = entry.data.get(CONF_TEMPERATURE_UNIT, UNIT_CELSIUS)
        if configured_unit == UNIT_FAHRENHEIT:
            self._unit = UnitOfTemperature.FAHRENHEIT
            self._attr_min_temp = MIN_TEMP_F
            self._attr_max_temp = MAX_TEMP_F
        else:
            self._unit = UnitOfTemperature.CELSIUS
            self._attr_min_temp = MIN_TEMP_C
            self._attr_max_temp = MAX_TEMP_C
        if _HAS_NATIVE_API:
            self._attr_native_temperature_unit = self._unit
        else:
            self._attr_temperature_unit = self._unit

    @property
    def device_info(self):
        """Return device information."""
        return device_info(self._entry.entry_id)

    @property
    def native_current_temperature(self) -> float | None:
        """Return the current temperature."""
        if self.coordinator.data and "state" in self.coordinator.data:
            return self._in_unit(self.coordinator.data["state"].current_temp_c)
        return None

    def _in_unit(self, temp_c: float | None) -> float | None:
        if temp_c is not None and self._unit == UnitOfTemperature.FAHRENHEIT:
            return round(temp_c * 9/5 + 32, 1)
        return temp_c

    @property
    def native_target_temperature(self) -> float | None:
        """Return the Heat Up Target (what a boil heats to).

        water_heater.set_temperature sets it, as it always set the kettle's
        target, so existing automations keep working.
        """
        return self._in_unit(self.coordinator.targets.heat_target)

    if not _HAS_NATIVE_API:
        current_temperature = native_current_temperature
        target_temperature = native_target_temperature

    @property
    def current_operation(self) -> str:
        """Return current operation (off, heat, warm)."""
        if not self.coordinator.data or "state" not in self.coordinator.data:
            return OPERATION_MODE_OFF

        state = self.coordinator.data["state"]

        if state.is_off:
            return OPERATION_MODE_OFF
        elif state.is_heating:
            return OPERATION_MODE_HEAT
        elif state.warming or state.is_holding:
            return OPERATION_MODE_WARM
        else:
            # S_Standby, S_HeatOff without warming = effectively off
            return OPERATION_MODE_OFF

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra state attributes.

        hold_temperature is the Hold Target, shown here for reference; set it
        with number.set_value on the Hold Target entity.
        """
        if not self.coordinator.data or "state" not in self.coordinator.data:
            return None
        coordinator = self.coordinator
        state = coordinator.data["state"]
        hold_ends = coordinator.hold_timer.ends_at(coordinator.hold_minutes)
        seconds = coordinator.heating.seconds_to_target
        return {
            "docked": state.is_docked,
            "hold_temperature": self._in_unit(coordinator.targets.hold_target),
            # For the dashboard card; not recorded (see _unrecorded_attributes).
            "kettle_mode": base_mode(state.mode).removeprefix("S_") or None,
            "time_to_target": None if seconds is None else int(round(seconds)),
            "hold_ends": hold_ends.isoformat() if hold_ends else None,
            "brew_presets": coordinator.presets,
        }

    def _to_celsius(self, temperature: float) -> float:
        if self._unit == UnitOfTemperature.FAHRENHEIT:
            return (temperature - 32) * 5/9
        return temperature

    async def async_heat_to(
        self, temperature: float | None = None, preset: str | None = None
    ) -> None:
        """fellow.heat_to: set the Heat Up Target and start a boil.

        Give a temperature, in the unit the kettle is set up with, or the
        name of a brew preset.
        """
        if preset is not None:
            presets = self.coordinator.presets
            match = next((n for n in presets if n.casefold() == preset.casefold()), None)
            if match is None:
                raise HomeAssistantError(
                    f"No brew preset {preset!r}; the presets are: {', '.join(presets)}"
                )
            temperature = presets[match]
        if temperature is None:
            raise HomeAssistantError("Give a temperature or a preset")
        if not self._attr_min_temp <= temperature <= self._attr_max_temp:
            raise HomeAssistantError(
                f"Temperature must be between {self._attr_min_temp} and "
                f"{self._attr_max_temp} {self._unit}"
            )
        await self.coordinator.async_heat_to(self._to_celsius(temperature))

    async def async_play_sound(self, sound: str) -> None:
        """fellow.play_sound: play a built-in buzzer tune."""
        await self.coordinator.async_play_sound(sound)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set new target temperature using batched dial rotation."""
        temperature = kwargs.get("temperature")
        if temperature is None:
            return

        temp_celsius = self._to_celsius(temperature)

        # Same as setting Heat Up Target: written to the kettle now, or when a
        # lowered hold ends.
        await self.coordinator.async_set_heat_target(temp_celsius)

        await self.coordinator.async_request_refresh()

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        """Set operation mode."""
        if operation_mode == OPERATION_MODE_OFF:
            await self.hass.async_add_executor_job(
                self.coordinator.client.stop_heating
            )
            await self.hass.async_add_executor_job(self.coordinator.client.end_hold)
        elif operation_mode == OPERATION_MODE_HEAT:
            await self.coordinator.async_before_boil()
            await self.hass.async_add_executor_job(
                self.coordinator.client.start_heating
            )
        elif operation_mode == OPERATION_MODE_WARM:
            # Like the Warming / Holding switch: a hold only comes from a boil.
            state = (self.coordinator.data or {}).get("state")
            if not (state and state.is_holding):
                raise HomeAssistantError(KEEP_WARM_HINT)

        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the kettle on and start heating."""
        await self.coordinator.async_before_boil()
        await self.hass.async_add_executor_job(
            self.coordinator.client.start_heating
        )
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the kettle off."""
        await self.hass.async_add_executor_job(
            self.coordinator.client.stop_heating
        )
        await self.hass.async_add_executor_job(self.coordinator.client.end_hold)
        await self.coordinator.async_request_refresh()
