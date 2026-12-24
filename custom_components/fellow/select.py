"""Select platform for Stagg EKG integration."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import AddConfigEntryEntitiesCallback, StaggEKGDataUpdateCoordinator
from . import settings as kettle_settings
from .const import device_info
from .entity import KettleSettingEntity
from .kettle import HOLD_MINUTES_OPTIONS
from .presets import preset_for


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Stagg EKG selects."""
    coordinator: StaggEKGDataUpdateCoordinator = entry.runtime_data

    async_add_entities([
        StaggEKGHoldDurationSelect(coordinator, entry),
        StaggEKGClockDisplaySelect(coordinator, entry),
        StaggEKGLanguageSelect(coordinator, entry),
        StaggEKGScheduleSelect(coordinator, entry),
        StaggEKGBrewPresetSelect(coordinator, entry),
    ])


def _label(minutes: int) -> str:
    return f"{minutes} min"


class StaggEKGHoldDurationSelect(CoordinatorEntity, SelectEntity):
    """How long the kettle holds temperature after a boil.

    A regular control rather than a configuration entity, so it shows on
    dashboards next to the Heating switch: it's something people change
    from day to day.
    """

    _attr_options = [_label(m) for m in HOLD_MINUTES_OPTIONS]

    def __init__(
        self, coordinator: StaggEKGDataUpdateCoordinator, entry: ConfigEntry
    ) -> None:
        """Initialize the select."""
        super().__init__(coordinator)
        self._entry = entry
        self._attr_has_entity_name = True
        self._attr_unique_id = f"{entry.entry_id}_hold_duration"
        self._attr_name = "Hold Duration"
        self._attr_icon = "mdi:timer-sand"

    @property
    def device_info(self):
        """Return device information."""
        return device_info(self._entry.entry_id)

    @property
    def current_option(self) -> str | None:
        """Return the hold duration the kettle reports."""
        minutes = self.coordinator.hold_minutes
        return _label(minutes) if minutes in HOLD_MINUTES_OPTIONS else None

    async def async_select_option(self, option: str) -> None:
        """Write the chosen hold duration to the kettle."""
        minutes = int(option.split()[0])
        try:
            await self.coordinator.async_write_setting(
                self.coordinator.client.set_hold_minutes, minutes
            )
        except Exception as err:
            raise HomeAssistantError(f"Couldn't set the hold to {option}: {err}") from err
        self.async_write_ha_state()


class StaggEKGClockDisplaySelect(KettleSettingEntity, SelectEntity):
    """What the kettle's screen shows while idle: no clock, digital or analog.

    With the clock off, the kettle turns its backlight off after a while.
    """

    _attr_options = list(kettle_settings.CLOCK_MODES.values())

    def __init__(
        self, coordinator: StaggEKGDataUpdateCoordinator, entry: ConfigEntry
    ) -> None:
        """Initialize the select."""
        super().__init__(
            coordinator, entry, kettle_settings.CLOCK_MODE,
            "clock_display", "mdi:clock-outline",
        )

    @property
    def current_option(self) -> str | None:
        """Return the clock display the kettle reports."""
        return kettle_settings.get_option(
            self.coordinator.settings, self._key, kettle_settings.CLOCK_MODES
        )

    async def async_select_option(self, option: str) -> None:
        """Change the clock display."""
        await self._async_write(
            "the clock display", self.coordinator.client.set_clock_mode, option
        )


class StaggEKGLanguageSelect(KettleSettingEntity, SelectEntity):
    """The language of the kettle's menus."""

    _attr_options = list(kettle_settings.LANGUAGES.values())

    def __init__(
        self, coordinator: StaggEKGDataUpdateCoordinator, entry: ConfigEntry
    ) -> None:
        """Initialize the select."""
        super().__init__(
            coordinator, entry, kettle_settings.LANGUAGE,
            "display_language", "mdi:translate",
        )

    @property
    def current_option(self) -> str | None:
        """Return the language the kettle reports."""
        return kettle_settings.get_option(
            self.coordinator.settings, self._key, kettle_settings.LANGUAGES
        )

    async def async_select_option(self, option: str) -> None:
        """Change the kettle's language."""
        await self._async_write(
            "the display language",
            self.coordinator.client.write_setting,
            self._key,
            kettle_settings.option_index(kettle_settings.LANGUAGES, option),
        )


class StaggEKGScheduleSelect(KettleSettingEntity, SelectEntity):
    """The kettle's own schedule: off, once or daily.

    The kettle starts the boil itself at Schedule Time, heating to Schedule
    Temperature, so it works even when Home Assistant is down.
    """

    _attr_entity_category = None  # a control people change, not setup
    _attr_options = list(kettle_settings.SCHEDULE_MODES.values())

    def __init__(
        self, coordinator: StaggEKGDataUpdateCoordinator, entry: ConfigEntry
    ) -> None:
        """Initialize the select."""
        super().__init__(
            coordinator, entry, kettle_settings.SCHEDULE_MODE,
            "schedule", "mdi:calendar-clock",
        )

    @property
    def current_option(self) -> str | None:
        """Return the schedule mode the kettle reports."""
        return kettle_settings.get_option(
            self.coordinator.settings, self._key, kettle_settings.SCHEDULE_MODES
        )

    async def async_select_option(self, option: str) -> None:
        """Turn the schedule off, or on once or daily."""
        await self._async_write(
            "the schedule", self.coordinator.client.set_schedule_mode, option
        )


# Two temperatures this close (in the kettle's unit) match a preset.
_PRESET_TOLERANCE = {False: 0.25, True: 0.6}


class StaggEKGBrewPresetSelect(CoordinatorEntity, SelectEntity):
    """Pick a brew preset to set the Heat Up Target; doesn't start a boil.

    Shows the preset matching the Heat Up Target, if any. The presets are
    set under Configure.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "brew_preset"
    _attr_icon = "mdi:tea"

    def __init__(
        self, coordinator: StaggEKGDataUpdateCoordinator, entry: ConfigEntry
    ) -> None:
        """Initialize the select."""
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_brew_preset"
        self._attr_options = list(coordinator.presets)

    @property
    def device_info(self):
        """Return device information."""
        return device_info(self._entry.entry_id)

    @property
    def current_option(self) -> str | None:
        """Return the preset matching the Heat Up Target."""
        coordinator = self.coordinator
        return preset_for(
            coordinator.presets,
            coordinator.from_celsius(coordinator.targets.heat_target),
            _PRESET_TOLERANCE[coordinator.fahrenheit],
        )

    @property
    def extra_state_attributes(self):
        """The presets and their temperatures, in the kettle's unit."""
        return {"presets": self.coordinator.presets}

    async def async_select_option(self, option: str) -> None:
        """Set the Heat Up Target to the preset."""
        temp = self.coordinator.presets[option]
        await self.coordinator.async_set_heat_target(self.coordinator.to_celsius(temp))
        self.async_write_ha_state()
