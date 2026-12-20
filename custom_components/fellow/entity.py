"""Base for entities backed by one of the kettle's saved settings."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import StaggEKGDataUpdateCoordinator
from .const import device_info


class KettleSettingEntity(CoordinatorEntity[StaggEKGDataUpdateCoordinator]):
    """A setting from `prtsettings`, read about once a minute.

    Unavailable when the kettle's firmware doesn't report the setting.
    """

    _attr_entity_category = EntityCategory.CONFIG
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: StaggEKGDataUpdateCoordinator,
        entry: ConfigEntry,
        key: str,
        translation_key: str,
        icon: str,
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._key = key
        # The name (and any option labels) come from strings.json.
        self._attr_translation_key = translation_key
        self._attr_unique_id = f"{entry.entry_id}_{translation_key}"
        self._attr_icon = icon

    @property
    def device_info(self):
        """Return device information."""
        return device_info(self._entry.entry_id)

    @property
    def available(self) -> bool:
        """Available while the kettle answers and reports this setting."""
        return super().available and self._key in self.coordinator.settings

    async def _async_write(self, description: str, write, *args) -> None:
        """Write the setting, turning a failure into an error shown to the user."""
        try:
            await self.coordinator.async_write_setting(write, *args)
        except Exception as err:
            raise HomeAssistantError(f"Couldn't set {description}: {err}") from err
