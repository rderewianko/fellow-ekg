"""Config flow for Stagg EKG integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers import selector
from homeassistant.helpers.device_registry import format_mac

try:  # Home Assistant 2025.1+
    from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
except ImportError:
    from homeassistant.components.dhcp import DhcpServiceInfo

from .const import (
    CONF_BREW_PRESETS,
    CONF_RAPID_RISE_AUTO_STOP,
    CONF_RAPID_RISE_THRESHOLD,
    CONF_SCAN_INTERVAL,
    CONF_TEMP_SET_METHOD,
    CONF_TEMPERATURE_UNIT,
    DEFAULT_RAPID_RISE_AUTO_STOP,
    DEFAULT_RAPID_RISE_THRESHOLD,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    MAX_RAPID_RISE_THRESHOLD,
    MIN_RAPID_RISE_THRESHOLD,
    TEMP_METHOD_DIAL,
    TEMP_METHOD_DIRECT,
    UNIT_CELSIUS,
    UNIT_FAHRENHEIT,
)
from .discovery import discover_kettles
from .kettle import StaggEKGClient
from .presets import (
    DEFAULT_PRESETS_C,
    DEFAULT_PRESETS_F,
    PresetError,
    convert_presets,
    parse_presets,
)

_LOGGER = logging.getLogger(__name__)

# Sentinel option in the discovery picker that means "skip the list and
# enter an IP by hand."
MANUAL_HOST_CHOICE = "manual"

STEP_MANUAL_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_TEMPERATURE_UNIT, default=UNIT_CELSIUS): vol.In(
            [UNIT_CELSIUS, UNIT_FAHRENHEIT]
        ),
    }
)


async def validate_input(hass: HomeAssistant, data: dict[str, Any]) -> dict[str, Any]:
    """Validate the user input allows us to connect.

    Data has the keys from STEP_USER_DATA_SCHEMA with values provided by the user.
    """
    client = StaggEKGClient(host=data[CONF_HOST])

    try:
        # Try to get state to verify connectivity
        state = await hass.async_add_executor_job(client.get_state)
    except Exception as err:
        _LOGGER.error("Cannot connect to kettle: %s", err)
        raise CannotConnect

    # Return info that you want to store in the config entry.
    return {"title": f"Stagg EKG+ ({data[CONF_HOST]})"}


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Stagg EKG."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize config flow state."""
        self._discovered: list[str] = []
        self._dhcp_host: str | None = None

    async def async_step_dhcp(
        self, discovery_info: DhcpServiceInfo
    ) -> ConfigFlowResult:
        """A kettle (hostname EKG-...) joined the network.

        Its MAC address becomes the entry's unique id, so a new IP address is
        picked up by the existing entry instead of offered as a new kettle.
        """
        host = discovery_info.ip
        await self.async_set_unique_id(format_mac(discovery_info.macaddress))
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})
        # Entries made before discovery existed have no unique id: match them
        # by address, and give them the MAC for next time.
        for entry in self._async_current_entries(include_ignore=False):
            if entry.data.get(CONF_HOST) == host:
                if entry.unique_id is None:
                    self.hass.config_entries.async_update_entry(
                        entry, unique_id=self.unique_id
                    )
                return self.async_abort(reason="already_configured")
        try:
            await validate_input(self.hass, {CONF_HOST: host})
        except CannotConnect:
            return self.async_abort(reason="cannot_connect")
        self._dhcp_host = host
        self.context["title_placeholders"] = {"host": host}
        return await self.async_step_dhcp_confirm()

    async def async_step_dhcp_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the temperature unit, then add the discovered kettle."""
        if user_input is not None:
            data = {CONF_HOST: self._dhcp_host, **user_input}
            return self.async_create_entry(
                title=f"Stagg EKG+ ({self._dhcp_host})", data=data
            )
        return self.async_show_form(
            step_id="dhcp_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_TEMPERATURE_UNIT, default=UNIT_CELSIUS): vol.In(
                        [UNIT_CELSIUS, UNIT_FAHRENHEIT]
                    ),
                }
            ),
            description_placeholders={"host": self._dhcp_host},
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Run discovery first, then route to the picker or manual entry."""
        self._discovered = await discover_kettles(self.hass)
        if self._discovered:
            return await self.async_step_pick()
        return await self.async_step_manual()

    async def async_step_pick(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user choose a discovered kettle or fall through to manual entry."""
        errors: dict[str, str] = {}
        if user_input is not None:
            choice = user_input[CONF_HOST]
            if choice == MANUAL_HOST_CHOICE:
                return await self.async_step_manual()
            data = {
                CONF_HOST: choice,
                CONF_TEMPERATURE_UNIT: user_input[CONF_TEMPERATURE_UNIT],
            }
            try:
                info = await validate_input(self.hass, data)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except Exception:  # pylint: disable=broad-except
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(title=info["title"], data=data)

        host_options = {ip: ip for ip in self._discovered}
        host_options[MANUAL_HOST_CHOICE] = "Enter IP manually"

        return self.async_show_form(
            step_id="pick",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST, default=self._discovered[0]): vol.In(
                        host_options
                    ),
                    vol.Required(
                        CONF_TEMPERATURE_UNIT, default=UNIT_CELSIUS
                    ): vol.In([UNIT_CELSIUS, UNIT_FAHRENHEIT]),
                }
            ),
            errors=errors,
        )

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manual host entry (used when discovery finds nothing or user opts out)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                info = await validate_input(self.hass, user_input)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except Exception:  # pylint: disable=broad-except
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(title=info["title"], data=user_input)

        return self.async_show_form(
            step_id="manual", data_schema=STEP_MANUAL_DATA_SCHEMA, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Get the options flow for this handler."""
        return OptionsFlowHandler()


class OptionsFlowHandler(config_entries.OptionsFlow):
    """Handle options flow for Stagg EKG."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        errors: dict[str, str] = {}
        placeholders = {"error": ""}
        if user_input is not None:
            # Update kettle units if changed
            new_unit = user_input[CONF_TEMPERATURE_UNIT]
            current_unit = self.config_entry.data.get(CONF_TEMPERATURE_UNIT, UNIT_CELSIUS)
            presets = user_input.get(CONF_BREW_PRESETS, "")
            if new_unit != current_unit:
                # Presets are in the kettle's unit: convert them with it.
                presets = convert_presets(presets, new_unit == UNIT_FAHRENHEIT)
            limits = (104, 212) if new_unit == UNIT_FAHRENHEIT else (40, 100)
            try:
                parse_presets(presets, *limits)
            except PresetError as err:
                errors[CONF_BREW_PRESETS] = "invalid_presets"
                placeholders["error"] = str(err)
        if user_input is not None and not errors:
            user_input = {**user_input, CONF_BREW_PRESETS: presets}

            if new_unit != current_unit:
                # Update the kettle's unit setting
                client = StaggEKGClient(host=self.config_entry.data[CONF_HOST])
                try:
                    if new_unit == UNIT_CELSIUS:
                        await self.hass.async_add_executor_job(client.set_units_celsius)
                    else:
                        await self.hass.async_add_executor_job(client.set_units_fahrenheit)
                except Exception as err:
                    _LOGGER.error("Failed to update kettle units: %s", err)

            # Update config entry with new data
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={**self.config_entry.data, **user_input}
            )
            return self.async_create_entry(title="", data={})

        # After an error, show what was entered rather than what's saved.
        source = {**self.config_entry.data, **(user_input or {})}
        current_unit = source.get(CONF_TEMPERATURE_UNIT, UNIT_CELSIUS)
        current_method = source.get(
            CONF_TEMP_SET_METHOD, TEMP_METHOD_DIRECT
        )
        current_auto_stop = source.get(
            CONF_RAPID_RISE_AUTO_STOP, DEFAULT_RAPID_RISE_AUTO_STOP
        )
        current_threshold = source.get(
            CONF_RAPID_RISE_THRESHOLD, DEFAULT_RAPID_RISE_THRESHOLD
        )
        current_interval = source.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
        )
        current_presets = source.get(
            CONF_BREW_PRESETS,
            DEFAULT_PRESETS_F if current_unit == UNIT_FAHRENHEIT else DEFAULT_PRESETS_C,
        )

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_TEMPERATURE_UNIT,
                        default=current_unit
                    ): vol.In([UNIT_CELSIUS, UNIT_FAHRENHEIT]),
                    vol.Required(
                        CONF_TEMP_SET_METHOD,
                        default=current_method,
                    ): vol.In([TEMP_METHOD_DIRECT, TEMP_METHOD_DIAL]),
                    vol.Required(
                        CONF_RAPID_RISE_AUTO_STOP,
                        default=current_auto_stop,
                    ): bool,
                    vol.Required(
                        CONF_RAPID_RISE_THRESHOLD,
                        default=current_threshold,
                    ): vol.All(
                        vol.Coerce(float),
                        vol.Range(
                            min=MIN_RAPID_RISE_THRESHOLD,
                            max=MAX_RAPID_RISE_THRESHOLD,
                        ),
                    ),
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=current_interval,
                    ): vol.All(
                        vol.Coerce(int),
                        vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
                    ),
                    vol.Required(
                        CONF_BREW_PRESETS,
                        default=current_presets,
                    ): selector.TextSelector(
                        selector.TextSelectorConfig(multiline=True)
                    ),
                }
            ),
            errors=errors,
            description_placeholders=placeholders,
        )


class CannotConnect(HomeAssistantError):
    """Error to indicate we cannot connect."""
