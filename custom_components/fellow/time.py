"""Time platform: when the kettle's own schedule starts a boil."""
from __future__ import annotations

from datetime import time as dt_time

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from . import AddConfigEntryEntitiesCallback, StaggEKGDataUpdateCoordinator
from . import settings as kettle_settings
from .entity import KettleSettingEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the schedule time."""
    async_add_entities([StaggEKGScheduleTime(entry.runtime_data, entry)])


class StaggEKGScheduleTime(KettleSettingEntity, TimeEntity):
    """When the kettle's schedule boils, by the kettle's own clock.

    Turn on Sync Clock so the kettle's clock matches Home Assistant's.
    """

    _attr_entity_category = None  # a control people change, not setup

    def __init__(
        self, coordinator: StaggEKGDataUpdateCoordinator, entry: ConfigEntry
    ) -> None:
        """Initialize the time."""
        super().__init__(
            coordinator, entry, kettle_settings.SCHEDULE_TIME,
            "schedule_time", "mdi:clock-start",
        )

    @property
    def native_value(self) -> dt_time | None:
        """Return the scheduled time."""
        scheduled = kettle_settings.get_schedule_time(self.coordinator.settings)
        return dt_time(*scheduled) if scheduled else None

    async def async_set_value(self, value: dt_time) -> None:
        """Change the scheduled time."""
        await self._async_write(
            "the schedule time",
            self.coordinator.client.set_schedule_time,
            value.hour,
            value.minute,
        )
