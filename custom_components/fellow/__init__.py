"""The Fellow Stagg EKG+ integration."""
from __future__ import annotations

import asyncio
import logging
from time import monotonic
from datetime import timedelta
from functools import partial
from pathlib import Path

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

try:  # Home Assistant 2025.2+
    from homeassistant.helpers.entity_platform import (
        AddConfigEntryEntitiesCallback,
    )
except ImportError:
    from homeassistant.helpers.entity_platform import (
        AddEntitiesCallback as AddConfigEntryEntitiesCallback,
    )

from .const import (
    DEFAULT_RAPID_RISE_AUTO_STOP,
    DEFAULT_RAPID_RISE_THRESHOLD,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    EVENT_FELLOW,
    EVENT_RAPID_RISE,
    EVENT_RAPID_RISE_STOP_FAILED,
)
from . import energy, settings as kettle_settings
from .dock import LIFTED, SET_DOWN, DockTracker
from .eta import HeatingEstimator
from .events import (
    LIFTED_OFF_BASE,
    PLACED_ON_BASE,
    RAPID_RISE,
    BoilCycleTracker,
)
from .polling import poll_interval
from .kettle import KettleCliMutedError, KettleTransientError, StaggEKGClient
from .targets import HoldTimer, TargetManager
from .rise import (
    ACTION_GIVE_UP,
    ACTION_SEND,
    STOP_PENDING,
    STOP_STOPPED,
    AutoStopTracker,
    RapidRiseDetector,
)

# Polling runs at this interval while the kettle is heating, holding, or
# being stopped after a rapid rise, and after a failed poll; the configured
# scan_interval applies only while it's idle. Rapid-rise detection and the
# failure counts below assume polls this close together.
ACTIVE_SCAN_INTERVAL = timedelta(seconds=DEFAULT_SCAN_INTERVAL)

# After this many consecutive transient failures, give up holding the
# last known state and let HA mark the device unavailable. Failed polls
# run at ACTIVE_SCAN_INTERVAL, so that's roughly half a minute of staleness — long enough to
# absorb the "kettle just turned off" window, short enough that a truly
# offline kettle doesn't show stale data forever.
MAX_CONSECUTIVE_TRANSIENT_FAILURES = 6

# The Power sensor goes off after this many failed polls in a row, well
# before the rest of the device goes unavailable. The kettle's usual "not
# answering while it turns off" blip is a single failed poll.
POWER_OFF_AFTER_FAILURES = 2

# Settings (hold duration, clock display, pre-boil, ...) aren't live state,
# so they're re-read about once a minute rather than every poll; that still
# picks up a change made from the kettle's own menu.
SETTINGS_REFRESH_SECONDS = 60

# With Sync Clock on, the kettle's clock is checked this often.
CLOCK_CHECK_SECONDS = 60
# After this many corrections in a row that didn't take, check hourly.
CLOCK_SYNC_MAX_FAILURES = 3
CLOCK_SYNC_BACKOFF_SECONDS = 3600

# The firmware version is re-read this often, to pick up an update.
FIRMWARE_REFRESH_SECONDS = 6 * 3600

# A Repairs issue is raised once the kettle hasn't answered for this long.
UNREACHABLE_ISSUE_SECONDS = 3600
ISSUE_UNREACHABLE = "unreachable"
ISSUE_CLI_MUTED = "cli_muted"

# A failed Hold Target / Heat Up Target write is retried at most this often.
TARGET_RETRY_SECONDS = 60

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.WATER_HEATER,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SELECT,
    Platform.NUMBER,
    Platform.TIME,
]


CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# The dashboard card (custom:fellow-kettle-card), served from this folder.
CARD_URL = f"/{DOMAIN}/fellow-kettle-card.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the dashboard card and load it in every dashboard."""
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    path = Path(__file__).with_name("fellow-kettle-card.js")
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(path), True)]
    )
    # The version busts the browser cache when the card changes.
    version = (await hass.async_add_executor_job(path.stat)).st_mtime_ns
    add_extra_js_url(hass, f"{CARD_URL}?v={version}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Stagg EKG from a config entry."""
    from .const import (
        CONF_BREW_PRESETS,
        CONF_RAPID_RISE_AUTO_STOP,
        CONF_RAPID_RISE_THRESHOLD,
        CONF_SCAN_INTERVAL,
        CONF_TEMP_SET_METHOD,
        CONF_TEMPERATURE_UNIT,
        TEMP_METHOD_DIRECT,
        UNIT_CELSIUS,
        UNIT_FAHRENHEIT,
    )
    from .presets import (
        DEFAULT_PRESETS_C,
        DEFAULT_PRESETS_F,
        PresetError,
        parse_presets,
    )

    host = entry.data["host"]
    # Options take precedence over the original entry data so changes from
    # the options flow apply without re-adding the integration.
    temp_method = entry.options.get(
        CONF_TEMP_SET_METHOD,
        entry.data.get(CONF_TEMP_SET_METHOD, TEMP_METHOD_DIRECT),
    )

    # Create API client
    client = StaggEKGClient(host=host, temp_method=temp_method)

    # Sync kettle units with configured preference
    configured_unit = entry.data.get(CONF_TEMPERATURE_UNIT, UNIT_CELSIUS)
    try:
        if configured_unit == UNIT_CELSIUS:
            await hass.async_add_executor_job(client.set_units_celsius)
        else:
            await hass.async_add_executor_job(client.set_units_fahrenheit)
    except Exception as err:
        _LOGGER.warning("Failed to sync kettle temperature units: %s", err)

    rise_threshold = entry.options.get(
        CONF_RAPID_RISE_THRESHOLD,
        entry.data.get(CONF_RAPID_RISE_THRESHOLD, DEFAULT_RAPID_RISE_THRESHOLD),
    )
    rise_auto_stop = entry.options.get(
        CONF_RAPID_RISE_AUTO_STOP,
        entry.data.get(CONF_RAPID_RISE_AUTO_STOP, DEFAULT_RAPID_RISE_AUTO_STOP),
    )

    scan_interval = entry.options.get(
        CONF_SCAN_INTERVAL,
        entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
    )

    # Heat Up Target / Hold Target live in Home Assistant, since the kettle
    # has only one target; saved so a restart mid-hold doesn't lose them.
    store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.targets")
    # The settings Energy Saving changed, to put back when it's turned off.
    energy_store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.energy_saving")

    # Create update coordinator
    coordinator = StaggEKGDataUpdateCoordinator(
        hass,
        client,
        entry_id=entry.entry_id,
        rise_threshold=rise_threshold,
        rise_auto_stop=rise_auto_stop,
        scan_interval=scan_interval,
        targets=TargetManager.from_dict(await store.async_load()),
        targets_store=store,
        energy_store=energy_store,
        energy_remembered=((await energy_store.async_load()) or {}).get("remembered"),
    )

    fahrenheit = configured_unit == UNIT_FAHRENHEIT
    default_presets = DEFAULT_PRESETS_F if fahrenheit else DEFAULT_PRESETS_C
    limits = (104, 212) if fahrenheit else (40, 100)
    try:
        coordinator.presets = parse_presets(
            entry.data.get(CONF_BREW_PRESETS, default_presets), *limits
        )
    except PresetError as err:
        _LOGGER.warning("Ignoring the brew presets (%s); using the defaults", err)
        coordinator.presets = parse_presets(default_presets, *limits)
    coordinator.fahrenheit = fahrenheit

    # Fetch initial data
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator

    # Forward setup to platforms
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.update_device_firmware()

    # Reload when options change so settings like temp_set_method take
    # effect without an HA restart.
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the integration when the user changes options."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


class StaggEKGDataUpdateCoordinator(DataUpdateCoordinator):
    """Class to manage fetching Stagg EKG data."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: StaggEKGClient,
        entry_id: str | None = None,
        rise_threshold: float = DEFAULT_RAPID_RISE_THRESHOLD,
        rise_auto_stop: bool = DEFAULT_RAPID_RISE_AUTO_STOP,
        scan_interval: int = DEFAULT_SCAN_INTERVAL,
        targets: TargetManager | None = None,
        targets_store: Store | None = None,
        energy_store: Store | None = None,
        energy_remembered: dict | None = None,
    ) -> None:
        """Initialize."""
        self.client = client
        self.entry_id = entry_id
        self._consecutive_transient_failures = 0
        self.dock = DockTracker()
        self.targets = targets or TargetManager()
        self._targets_store = targets_store
        self.hold_timer = HoldTimer()
        self._next_target_retry = 0.0
        self.settings: dict[str, str] = {}
        self._next_settings_read = 0.0
        self.heating = HeatingEstimator()
        self.boil_cycle = BoilCycleTracker()
        # Set by the Sync Clock switch, which remembers it across restarts.
        self.sync_clock = False
        self._next_clock_check = 0.0
        self._clock_sync_failures = 0
        self.firmware_version: str | None = None
        self._next_firmware_read = 0.0
        self._failing_since: float | None = None
        # None while Energy Saving is off; {setting: previous value} while on.
        self.energy_remembered: dict[str, int] | None = energy_remembered
        # Brew presets {name: temperature in the kettle's unit}.
        self.presets: dict[str, float] = {}
        self.fahrenheit = False
        self._energy_store = energy_store
        self._idle_interval = timedelta(seconds=scan_interval)
        self.last_poll = None
        self.rise_detector = RapidRiseDetector(threshold=rise_threshold)
        self.rise_auto_stop = rise_auto_stop
        self.auto_stop = AutoStopTracker()
        self._stop_task: asyncio.Task | None = None

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=ACTIVE_SCAN_INTERVAL,
        )

    @property
    def hold_minutes(self) -> int | None:
        """The kettle's hold duration, from the latest settings read."""
        return kettle_settings.get_int(self.settings, kettle_settings.HOLD)

    @property
    def device_id(self) -> str | None:
        """This kettle's device registry id, for device trigger events."""
        if self.entry_id is None:
            return None
        # One device per config entry. (async_get_device is deprecated.)
        devices = dr.async_entries_for_config_entry(
            dr.async_get(self.hass), self.entry_id
        )
        return devices[0].id if devices else None

    def fire_event(self, event_type: str, **data) -> None:
        """Fire a device trigger event for this kettle."""
        device_id = self.device_id
        if device_id is None:
            return
        self.hass.bus.async_fire(
            EVENT_FELLOW, {"device_id": device_id, "type": event_type, **data}
        )

    @property
    def reachable(self) -> bool:
        """Whether the kettle is answering polls (what Power shows)."""
        return (
            self.last_update_success
            and self._consecutive_transient_failures < POWER_OFF_AFTER_FAILURES
        )

    async def _async_update_data(self):
        """Fetch data from API."""
        try:
            state = await self.hass.async_add_executor_job(self.client.get_state)
        except KettleCliMutedError as err:
            self._note_failure(muted=True)
            raise UpdateFailed(
                "The kettle's CLI returns no output (firmware 1.2.x?)"
            ) from err
        except KettleTransientError as err:
            self._note_failure()
            # The kettle stops answering HTTP (or returns truncated data)
            # for a few seconds when it transitions to Off. Hold the last
            # known state for a while instead of surfacing an error every
            # time that happens — but give up after enough consecutive
            # failures so HA can mark the device unavailable if it really
            # is offline.
            self._consecutive_transient_failures += 1
            self._set_poll_interval(busy=False)
            if (
                self.data is not None
                and self._consecutive_transient_failures
                <= MAX_CONSECUTIVE_TRANSIENT_FAILURES
            ):
                _LOGGER.debug(
                    "Kettle transient failure %d/%d, keeping last state: %s",
                    self._consecutive_transient_failures,
                    MAX_CONSECUTIVE_TRANSIENT_FAILURES,
                    err,
                )
                return self.data
            raise UpdateFailed(f"Kettle unresponsive: {err}")
        except Exception as err:
            self._note_failure()
            raise UpdateFailed(f"Error communicating with API: {err}")

        self._note_success()
        self._consecutive_transient_failures = 0
        self.last_poll = dt_util.utcnow()
        now = monotonic()

        if now >= self._next_settings_read:
            self._next_settings_read = now + SETTINGS_REFRESH_SECONDS
            try:
                self.settings = await self.hass.async_add_executor_job(
                    self.client.get_settings
                )
            except Exception as err:  # pylint: disable=broad-except
                _LOGGER.debug("Couldn't read the kettle settings: %s", err)
                self._next_settings_read = 0.0  # next poll

        if now >= self._next_firmware_read:
            await self._async_read_firmware(now)

        if self.sync_clock and now >= self._next_clock_check:
            await self._async_check_clock(now, state.clock)

        dock_change = self.dock.update(self.last_poll, state.is_docked)
        if dock_change == LIFTED:
            # Lifting usually means a refill, so clear any rapid-rise alert.
            self.rise_detector.reset()
            self.fire_event(LIFTED_OFF_BASE)
        elif dock_change == SET_DOWN:
            self.fire_event(PLACED_ON_BASE)

        for event_type in self.boil_cycle.update(state.mode):
            self.fire_event(event_type)

        self.heating.update(
            now, state.current_temp_c, state.is_heating, state.set_temp_c
        )

        if self.rise_detector.update(now, state.current_temp_c, state.is_heating):
            self._handle_rapid_rise(now)
        if not self.rise_detector.triggered:
            # New heat cycle or a lift: any auto-stop in progress is over.
            self.auto_stop.reset()
        self._drive_auto_stop(now, state.is_heating or state.is_holding)

        self.hold_timer.update(self.last_poll, state.mode)
        target = self.targets.poll(state.mode, state.set_temp_c, self.last_poll)
        if target is not None and now >= self._next_target_retry:
            if not await self.async_write_target(target):
                self._next_target_retry = now + TARGET_RETRY_SECONDS
        self._save_targets()

        self._set_poll_interval(
            busy=state.is_heating
            or state.is_holding
            or self.auto_stop.status == STOP_PENDING
        )

        return {"state": state}

    def _note_failure(self, *, muted: bool = False) -> None:
        """Raise a Repairs issue when the kettle is muted or long unreachable."""
        now = monotonic()
        if self._failing_since is None:
            self._failing_since = now
        if muted:
            self._create_issue(ISSUE_CLI_MUTED)
        elif now - self._failing_since >= UNREACHABLE_ISSUE_SECONDS:
            self._create_issue(ISSUE_UNREACHABLE)

    def _note_success(self) -> None:
        if self._failing_since is not None:
            self._failing_since = None
            for issue in (ISSUE_UNREACHABLE, ISSUE_CLI_MUTED):
                ir.async_delete_issue(self.hass, DOMAIN, self._issue_id(issue))

    def _issue_id(self, issue: str) -> str:
        return f"{issue}_{self.entry_id}"

    def _create_issue(self, issue: str) -> None:
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._issue_id(issue),
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key=issue,
            translation_placeholders={"host": self.client.base_url},
        )

    async def _async_read_firmware(self, now: float) -> None:
        self._next_firmware_read = now + FIRMWARE_REFRESH_SECONDS
        try:
            version = await self.hass.async_add_executor_job(
                self.client.get_firmware_version
            )
        except Exception as err:  # pylint: disable=broad-except
            _LOGGER.debug("Couldn't read the firmware version: %s", err)
            self._next_firmware_read = now + SETTINGS_REFRESH_SECONDS
            return
        if version and version != self.firmware_version:
            self.firmware_version = version
            self.update_device_firmware()

    def update_device_firmware(self) -> None:
        """Show the firmware version on the device page."""
        if self.firmware_version is None or self.entry_id is None:
            return
        registry = dr.async_get(self.hass)
        for device in dr.async_entries_for_config_entry(registry, self.entry_id):
            if device.sw_version != self.firmware_version:
                registry.async_update_device(device.id, sw_version=self.firmware_version)

    @property
    def energy_saving(self) -> bool:
        return self.energy_remembered is not None

    async def async_set_energy_saving(self, enabled: bool) -> None:
        """Turn Energy Saving on (remember, then change) or off (put back).

        Reads the settings first, so a change made on the kettle counts. If a
        write fails, what did change is remembered and the error is raised.
        """
        if enabled == self.energy_saving:
            return
        current = await self.hass.async_add_executor_job(self.client.get_settings)
        self.settings = current
        if enabled:
            remembered, writes = energy.plan_on(current)
            self.energy_remembered = {}
            try:
                for key, value in writes:
                    self.settings = await self.hass.async_add_executor_job(
                        self.client.apply_setting, key, value
                    )
                    self.energy_remembered[key] = remembered[key]
            finally:
                await self._async_save_energy()
        else:
            remaining = dict(self.energy_remembered or {})
            try:
                for key, value in energy.plan_off(remaining, current):
                    self.settings = await self.hass.async_add_executor_job(
                        self.client.apply_setting, key, value
                    )
                    remaining.pop(key)
                remaining = None
            finally:
                self.energy_remembered = remaining
                await self._async_save_energy()
        self.async_update_listeners()

    async def _async_save_energy(self) -> None:
        if self._energy_store is not None:
            await self._energy_store.async_save({"remembered": self.energy_remembered})

    def to_celsius(self, temp: float) -> float:
        """A temperature in the kettle's unit, in °C."""
        return (temp - 32) * 5 / 9 if self.fahrenheit else temp

    def from_celsius(self, celsius: float | None) -> float | None:
        if celsius is None or not self.fahrenheit:
            return celsius
        return round(celsius * 9 / 5 + 32, 1)

    async def async_play_sound(self, sound: str) -> None:
        try:
            await self.hass.async_add_executor_job(self.client.play_sound, sound)
        except Exception as err:
            raise HomeAssistantError(f"Couldn't play {sound}: {err}") from err

    async def _async_check_clock(self, now: float, kettle_clock: str) -> None:
        """Set the kettle's clock to Home Assistant's local time if it's off."""
        local = dt_util.now()
        if not kettle_settings.clock_needs_sync(kettle_clock, local.hour, local.minute):
            self._clock_sync_failures = 0
            self._next_clock_check = now + CLOCK_CHECK_SECONDS
            return
        if self._clock_sync_failures >= CLOCK_SYNC_MAX_FAILURES:
            # Corrections aren't taking; don't rewrite the clock every minute.
            _LOGGER.warning(
                "Kettle clock still reads %s after %d corrections; checking "
                "again in an hour",
                kettle_clock,
                self._clock_sync_failures,
            )
            self._clock_sync_failures = 0
            self._next_clock_check = now + CLOCK_SYNC_BACKOFF_SECONDS
            return
        self._next_clock_check = now + CLOCK_CHECK_SECONDS
        self._clock_sync_failures += 1
        _LOGGER.debug(
            "Kettle clock reads %s; setting it to %02d:%02d",
            kettle_clock, local.hour, local.minute,
        )
        try:
            await self.hass.async_add_executor_job(
                self.client.set_clock, local.hour, local.minute, local.second
            )
        except Exception as err:  # pylint: disable=broad-except
            _LOGGER.debug("Couldn't set the kettle clock: %s", err)

    def set_sync_clock(self, enabled: bool) -> None:
        """Turn Sync Clock on or off; on checks at the next poll."""
        self.sync_clock = enabled
        self._next_clock_check = 0.0
        self._clock_sync_failures = 0

    async def async_write_setting(self, write, *args) -> None:
        """Run a client setting write that returns the settings, and keep them."""
        self.settings = await self.hass.async_add_executor_job(write, *args)
        self._next_settings_read = monotonic() + SETTINGS_REFRESH_SECONDS
        self.async_update_listeners()

    async def async_heat_to(self, celsius: float) -> None:
        """Set the Heat Up Target and start a boil, in one step."""
        await self.async_set_heat_target(celsius)
        await self.async_before_boil()
        await self.hass.async_add_executor_job(self.client.start_heating)
        await self.async_request_refresh()

    def _set_poll_interval(self, *, busy: bool) -> None:
        self.update_interval = poll_interval(
            busy=busy,
            failures=self._consecutive_transient_failures,
            max_failures=MAX_CONSECUTIVE_TRANSIENT_FAILURES,
            active=ACTIVE_SCAN_INTERVAL,
            idle=self._idle_interval,
        )

    async def async_write_target(self, target: float, *, dial_ok: bool = False) -> bool:
        """Write a target the TargetManager asked for; True if it took.

        Mid-hold writes must use the direct command (write_target). With
        dial_ok, the configured method (set_temperature) is used instead, for
        a heat-up target set while no lowered hold is in place.
        """
        write = self.client.set_temperature if dial_ok else self.client.write_target
        try:
            await self.hass.async_add_executor_job(write, target)
        except Exception as err:  # pylint: disable=broad-except
            # Asked again on the next poll if it's still needed.
            _LOGGER.warning("Couldn't set the kettle target to %.1f C: %s", target, err)
            return False
        self.targets.written(target)
        self._save_targets()
        return True

    def _save_targets(self) -> None:
        if self.targets.changed and self._targets_store is not None:
            self.targets.changed = False
            self._targets_store.async_delay_save(self.targets.as_dict, 1)

    async def async_set_heat_target(self, celsius: float) -> None:
        state = (self.data or {}).get("state")
        target = self.targets.set_heat_target(celsius, bool(state and state.is_holding))
        if target is not None:
            await self.async_write_target(target, dial_ok=True)
        self._save_targets()

    async def async_set_hold_target(self, celsius: float) -> None:
        state = (self.data or {}).get("state")
        target = self.targets.set_hold_target(celsius, bool(state and state.is_holding))
        if target is not None:
            await self.async_write_target(target)
        self._save_targets()

    def set_hold_delay(self, minutes: float) -> None:
        self.targets.set_hold_delay(minutes)
        self._save_targets()

    async def async_before_boil(self) -> None:
        """Put the heat-up target back if a lowered hold is in place."""
        target = self.targets.before_boil()
        if target is not None:
            await self.async_write_target(target)

    def _handle_rapid_rise(self, now: float) -> None:
        """React to the first poll of a heat cycle that shows a rapid rise."""
        rate = self.rise_detector.triggered_rate
        threshold = self.rise_detector.threshold
        _LOGGER.warning(
            "Kettle temperature rising at %.2f °C/s (threshold %.2f °C/s); "
            "the kettle may be empty or very low on water%s",
            rate,
            threshold,
            ", stopping heat" if self.rise_auto_stop else "",
        )
        self.hass.bus.async_fire(
            EVENT_RAPID_RISE,
            {
                "rate": round(rate, 2),
                "threshold": threshold,
                "auto_stop": self.rise_auto_stop,
            },
        )
        self.fire_event(RAPID_RISE, rate=round(rate, 2), threshold=threshold)
        if self.rise_auto_stop:
            self.auto_stop.start(now)

    def _drive_auto_stop(self, now: float, running: bool) -> None:
        """Send another stop, or give up, based on what this poll saw.

        Each attempt runs as a background task so a slow or unresponsive
        kettle doesn't hold up polling; the next poll checks whether it
        worked.
        """
        in_flight = self._stop_task is not None and not self._stop_task.done()
        was_stopped = self.auto_stop.status == STOP_STOPPED
        action = self.auto_stop.poll(now, running, in_flight)
        if not was_stopped and self.auto_stop.status == STOP_STOPPED:
            _LOGGER.info(
                "Kettle stopped after rapid rise (%d attempt(s))",
                self.auto_stop.attempts,
            )
        if action == ACTION_SEND:
            self._stop_task = self.hass.async_create_background_task(
                self._async_stop_attempt(self.auto_stop.attempts),
                name=f"{DOMAIN} rapid-rise stop",
            )
        elif action == ACTION_GIVE_UP:
            self._give_up_auto_stop()

    async def _async_stop_attempt(self, attempt: int) -> None:
        """Send one stop. Retries come from later polls, not from here."""
        try:
            await self.hass.async_add_executor_job(
                partial(self.client.stop_heating, max_attempts=1)
            )
        except Exception as err:  # pylint: disable=broad-except
            _LOGGER.warning(
                "Rapid-rise stop attempt %d failed: %s", attempt, err
            )

    def _give_up_auto_stop(self) -> None:
        """Tell the user the kettle didn't turn off after a rapid rise."""
        attempts = self.auto_stop.attempts
        _LOGGER.error(
            "Kettle still on after %d stop attempt(s) following a rapid "
            "temperature rise; giving up",
            attempts,
        )
        self.hass.bus.async_fire(
            EVENT_RAPID_RISE_STOP_FAILED,
            {
                "rate": round(self.rise_detector.triggered_rate, 2),
                "attempts": attempts,
            },
        )
        persistent_notification.async_create(
            self.hass,
            "The kettle's temperature rose fast enough to suggest it is empty "
            f"or very low on water, and it did not turn off after {attempts} "
            "stop attempt(s). Check it now.",
            title="Fellow kettle did not turn off",
            notification_id=f"{DOMAIN}_rapid_rise_stop_failed",
        )
