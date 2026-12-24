"""Switch platform for Stagg EKG integration."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import AddConfigEntryEntitiesCallback, StaggEKGDataUpdateCoordinator
from . import settings as kettle_settings
from .const import device_info
from .entity import KettleSettingEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Stagg EKG switches."""
    coordinator: StaggEKGDataUpdateCoordinator = entry.runtime_data

    entities = [
        StaggEKGHeatingSwitch(coordinator, entry),
        StaggEKGWarmingSwitch(coordinator, entry),
        StaggEKGSettingSwitch(
            coordinator, entry, kettle_settings.PRE_BOIL, "pre_boil", "mdi:kettle-steam-outline"
        ),
        StaggEKGSettingSwitch(
            coordinator, entry, kettle_settings.CHIME, "ready_chime", "mdi:bell-ring-outline"
        ),
        StaggEKGSyncClockSwitch(coordinator, entry),
        StaggEKGEnergySavingSwitch(coordinator, entry),
    ]

    async_add_entities(entities)


class StaggEKGSwitchBase(CoordinatorEntity, SwitchEntity):
    """Base class for Stagg EKG switches."""

    def __init__(
        self, coordinator: StaggEKGDataUpdateCoordinator, entry: ConfigEntry
    ) -> None:
        """Initialize the switch."""
        super().__init__(coordinator)
        self._entry = entry
        self._attr_has_entity_name = True

    @property
    def device_info(self):
        """Return device information."""
        return device_info(self._entry.entry_id)


class StaggEKGHeatingSwitch(StaggEKGSwitchBase):
    """Switch to control heating."""

    def __init__(
        self, coordinator: StaggEKGDataUpdateCoordinator, entry: ConfigEntry
    ) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_heating"
        self._attr_name = "Heating"
        self._attr_icon = "mdi:fire"

    @property
    def is_on(self) -> bool:
        """Return true if heating is on."""
        if self.coordinator.data and "state" in self.coordinator.data:
            return self.coordinator.data["state"].is_heating
        return False

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn heating on."""
        # A lowered hold leaves the kettle at the Hold Target; boil to the
        # Heat Up Target instead.
        await self.coordinator.async_before_boil()
        # Use start_heating to properly wake screen and start heating
        await self.hass.async_add_executor_job(self.coordinator.client.start_heating)
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn heating off."""
        # Use stop_heating to properly stop and return to standby
        await self.hass.async_add_executor_job(self.coordinator.client.stop_heating)
        await self.coordinator.async_request_refresh()


KEEP_WARM_HINT = "To keep water warm, start a new boil with Heating."


class StaggEKGWarmingSwitch(StaggEKGSwitchBase):
    """On while the kettle holds the water at temperature after a boil.

    The kettle has no separate warming mode: it holds for the Hold Duration
    once a boil reaches its target. So this only reports the hold and lets
    you end it. Turning it on is refused, because a hold should only come
    from a boil and never run longer than configured. It doesn't drive the
    warming element directly.
    """

    def __init__(
        self, coordinator: StaggEKGDataUpdateCoordinator, entry: ConfigEntry
    ) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_warming"
        self._attr_name = "Warming / Holding"
        self._attr_icon = "mdi:fire-circle"

    @property
    def is_on(self) -> bool:
        """Return true if warming is on."""
        if self.coordinator.data and "state" in self.coordinator.data:
            state = self.coordinator.data["state"]
            return state.warming or state.is_holding
        return False

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Refuse: holds only come from a boil."""
        if self.is_on:
            return
        raise HomeAssistantError(KEEP_WARM_HINT)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """End the hold; the kettle turns off."""
        await self.hass.async_add_executor_job(self.coordinator.client.end_hold)
        await self.coordinator.async_request_refresh()


class StaggEKGSettingSwitch(KettleSettingEntity, SwitchEntity):
    """An on/off kettle setting: Pre-boil or Ready Chime.

    Pre-boil brings the water to a boil first, then lets it cool to the
    target. Ready Chime plays when the water reaches the target.
    """

    @property
    def is_on(self) -> bool | None:
        """Return the setting the kettle reports."""
        return kettle_settings.get_bool(self.coordinator.settings, self._key)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the setting on."""
        await self._async_write(
            self.name or self._key, self.coordinator.client.write_setting, self._key, 1
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the setting off."""
        await self._async_write(
            self.name or self._key, self.coordinator.client.write_setting, self._key, 0
        )


class StaggEKGSyncClockSwitch(CoordinatorEntity, SwitchEntity, RestoreEntity):
    """Keep the kettle's clock on Home Assistant's local time.

    Checked about once a minute; corrected when it's two or more minutes
    off, so daylight-saving changes and a clock reset by a power cut are
    picked up. Kept by Home Assistant, not the kettle, so it's remembered
    across restarts.
    """

    _attr_entity_category = EntityCategory.CONFIG
    _attr_has_entity_name = True
    _attr_translation_key = "sync_clock"
    _attr_icon = "mdi:clock-check-outline"

    def __init__(
        self, coordinator: StaggEKGDataUpdateCoordinator, entry: ConfigEntry
    ) -> None:
        """Initialize the switch."""
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_sync_clock"

    @property
    def device_info(self):
        """Return device information."""
        return device_info(self._entry.entry_id)

    async def async_added_to_hass(self) -> None:
        """Pick up where it was before the restart."""
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        self.coordinator.set_sync_clock(last is not None and last.state == STATE_ON)

    @property
    def is_on(self) -> bool:
        """Return whether the clock is being kept in sync."""
        return self.coordinator.sync_clock

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start syncing; the clock is checked at the next poll."""
        self.coordinator.set_sync_clock(True)
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop syncing."""
        self.coordinator.set_sync_clock(False)
        self.async_write_ha_state()


class StaggEKGEnergySavingSwitch(CoordinatorEntity, SwitchEntity):
    """Clock display off, hold at most 15 min and pre-boil off, in one go.

    Turning it off puts back what it changed, except a setting changed in
    the meantime. Remembered across restarts.
    """

    _attr_entity_category = EntityCategory.CONFIG
    _attr_has_entity_name = True
    _attr_translation_key = "energy_saving"
    _attr_icon = "mdi:leaf"

    def __init__(
        self, coordinator: StaggEKGDataUpdateCoordinator, entry: ConfigEntry
    ) -> None:
        """Initialize the switch."""
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_energy_saving"

    @property
    def device_info(self):
        """Return device information."""
        return device_info(self._entry.entry_id)

    @property
    def is_on(self) -> bool:
        """Return whether energy saving is on."""
        return self.coordinator.energy_saving

    @property
    def extra_state_attributes(self):
        """The settings it will put back when turned off."""
        return {"restores": self.coordinator.energy_remembered}

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Change the settings, remembering them."""
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Put the remembered settings back."""
        await self._async_set(False)

    async def _async_set(self, enabled: bool) -> None:
        try:
            await self.coordinator.async_set_energy_saving(enabled)
        except Exception as err:
            raise HomeAssistantError(
                f"Couldn't turn energy saving {'on' if enabled else 'off'}: {err}"
            ) from err
        finally:
            self.async_write_ha_state()
