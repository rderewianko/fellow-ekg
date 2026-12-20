# Fellow EKG Home Assistant Integration

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/custom-components/hacs)
[![License: Unlicense](https://img.shields.io/badge/License-Unlicense-blue.svg)](http://unlicense.org/)

A complete Home Assistant custom integration for Fellow EKG electric kettles (Stagg EKG, Stagg EKG+, Stagg EKG Pro, and Corvo EKG) with temperature control, automation support, and real-time monitoring.

Works with Fellow kettles on firmware that answers the kettle's local web API
(`http://<kettle>/cli?cmd=...`, firmware 1.1.x). Nothing to install on the
kettle and no cloud account: Home Assistant talks to it over your Wi-Fi.

> **Firmware 1.2.x:** Fellow's 1.2.x firmware mutes that API, so this
> integration can't read or control a kettle that has updated. Home Assistant
> raises a Repairs issue if that happens. Bluetooth is the only local way in
> on 1.2.x; this integration doesn't use it.

## Features

- **Control:** boil to a temperature (`fellow.heat_to`, a brew preset, the
  water heater entity or the dashboard card), stop, end a hold, emergency stop.
- **Two targets:** boil to one temperature and hold at a lower one, with time
  to pour in between.
- **Live status:** water temperature, mode, on/off the base, heating rate,
  time to target, when the hold ends, the kettle's no-water flag.
- **Kettle settings:** hold duration, clock display, language, pre-boil,
  ready chime, altitude, energy saving, and a clock kept in sync with Home
  Assistant.
- **The kettle's own schedule:** boil once or daily at a set time, even when
  Home Assistant is down.
- **Automations:** device triggers (boil started, water ready, lifted, set
  down, rapid rise), blueprints, and a buzzer for alerts.
- **Safety:** rapid temperature-rise detection (a likely empty kettle) with
  auto-stop.
- **Setup and upkeep:** found automatically on your network, follows a
  changed IP address, Repairs issues when it's unreachable, diagnostics for
  bug reports. English, Dutch, German and French.
- **Dashboard card** included, and a standalone Python API for scripts.

## Entities

| Entity | Type | Purpose |
|--------|------|---------|
| `water_heater.fellow_kettle` | Water Heater | Main control interface |
| `sensor.fellow_current_temperature` | Sensor | Real-time water temperature |
| `sensor.fellow_target_temperature` | Sensor | "Native Target Temperature": the kettle's own target, read-only: the Heat Up Target during a boil, the Hold Target during a lowered hold (`role` attribute says which) |
| `number.fellow_heat_up_target` | Number | What a boil heats to (the water heater's target) |
| `number.fellow_hold_target` | Number | What the kettle holds at after a boil |
| `number.fellow_hold_delay` | Number (minutes) | Time at the Heat Up Target after a boil, to pour, before dropping to the Hold Target (default 2) |
| `sensor.fellow_hold_ends` | Sensor (timestamp) | When the current hold ends, shown as a countdown |
| `sensor.fellow_mode` | Sensor | Operating mode (Off, Heat, Standby) |
| `switch.fellow_heating` | Switch | Heating element control |
| `switch.fellow_warming` | Switch | "Warming / Holding": on while the kettle holds the water at temperature after a boil; turning it off ends the hold |
| `binary_sensor.fellow_power` | Binary Sensor | On while the kettle answers Home Assistant; off after two failed polls in a row (about 15–30 s) |
| `binary_sensor.fellow_on_base` | Binary Sensor | "On base" while the kettle sits on its base, "Off base" when lifted |
| `select.fellow_hold_duration` | Select | How long the kettle holds temperature after a boil: 15, 30, 45 or 60 min |
| `button.fellow_emergency_stop` | Button | Kill switch: turns the heater and warmer off, whatever mode the kettle reports |
| `sensor.fellow_raw_status` | Sensor (diagnostic) | Mode and unrounded temperature from the latest poll; full `state` response in the `raw` attribute |
| `binary_sensor.fellow_rapid_temperature_rise` | Binary Sensor | Temperature climbing fast enough to suggest an empty kettle |
| `sensor.fellow_heating_rate` | Sensor | How fast the water is heating during a boil (°C/min or °F/min) |
| `sensor.fellow_time_to_target` | Sensor (duration) | Estimated time until the boil reaches its target; `ready_at` attribute |
| `select.fellow_clock_display` | Select (config) | Clock on the idle screen: Off, Digital or Analog |
| `select.fellow_display_language` | Select (config) | Language of the kettle's menus |
| `switch.fellow_pre_boil` | Switch (config) | Boil first, then cool to the target |
| `switch.fellow_ready_chime` | Switch (config) | Chime when the water reaches the target |
| `switch.fellow_sync_clock` | Switch (config) | Keep the kettle's clock on Home Assistant's time |
| `number.fellow_altitude` | Number (config, m) | Altitude, for the kettle's boiling point |
| `switch.fellow_energy_saving` | Switch (config) | Clock display off, hold at most 15 min, pre-boil off; turning it off puts them back |
| `select.fellow_schedule` | Select | The kettle's own schedule: Off, Once or Daily |
| `time.fellow_schedule_time` | Time | When the schedule boils, by the kettle's clock |
| `number.fellow_schedule_temperature` | Number | What the schedule boils to |
| `select.fellow_brew_preset` | Select | Pick a brew preset to set the Heat Up Target |
| `binary_sensor.fellow_no_water` | Binary Sensor | The kettle's own no-water flag (unavailable if the firmware doesn't report it) |
| `sensor.fellow_boiling_point` | Sensor (diagnostic) | The boiling point the kettle works out from its altitude |
| `button.fellow_play_chime` | Button | Play the kettle's chime, e.g. to find it |
| `button.fellow_play_sos` | Button | Play SOS on the kettle's buzzer |

Entity IDs follow your device's name, so yours may differ (for example
`switch.stagg_ekg_pre_boil`).

## Installation

### HACS (Recommended)

1. Make sure [HACS](https://hacs.xyz/) is installed
2. Add this repository as a custom repository:
   - Go to HACS → Integrations
   - Click the three dots in the top right
   - Select "Custom repositories"
   - Add repository URL: `https://github.com/rderewianko/fellow-ekg`
   - Category: Integration
3. Click "Install" on the Stagg EKG+ integration
4. Restart Home Assistant
5. Add the integration:
   - Go to Settings → Devices & Services → Add Integration
   - Search for "Fellow Stagg EKG+"
   - Enter your kettle's IP address
   - Choose temperature unit (Celsius or Fahrenheit)

### Manual Installation

1. Download the `custom_components/fellow` folder
2. Copy it to your Home Assistant `config/custom_components/` directory
3. Restart Home Assistant
4. Add the integration via Settings → Devices & Services

## Configuration

### Discovery

Home Assistant notices the kettle when it joins your network (its hostname
starts with `EKG-`) and offers it under Settings → Devices & Services →
**Discovered**. A kettle found this way is tracked by its MAC address, so if
its IP address changes, the integration follows it. Adding the integration
by hand also scans your network for kettles first.

### Finding Your Kettle's IP Address

The kettle connects to your WiFi network. Find its IP address:

1. Check your router's DHCP client list
2. Look for a device named:
   - "Stagg EKG" or "Fellow"
   - "espressif" (the ESP32 manufacturer)
   - May include part of the MAC address (e.g., "espressif 16:b0")
3. Note the IP address (e.g., `192.168.1.100`)

**Tip:** Set a static IP or DHCP reservation for your kettle to prevent the address from changing.

### Setup

1. Go to Settings → Devices & Services → Add Integration
2. Search for "Fellow Stagg EKG+"
3. Enter configuration:
   - **Host:** Your kettle's IP address
   - **Temperature Unit:** Choose Celsius or Fahrenheit
4. Click Submit

The integration will sync the temperature unit with your kettle's LCD display.

### Changing Temperature Units

1. Go to Settings → Devices & Services
2. Find "Stagg EKG+"
3. Click "CONFIGURE"
4. Select your preferred unit
5. Submit - the kettle display updates immediately

### Heat Up Target and Hold Target

The kettle has a single target temperature: it heats to it, then holds there.
To boil hot but keep the water at a gentler temperature, set **Hold Target**
below **Heat Up Target**.

When a boil finishes and the kettle starts holding, the integration waits
**Hold Delay** minutes (default 2), so there's time to pour at the full
temperature, then lowers the kettle's target to the Hold Target. Lifting the
kettle to pour during the delay doesn't restart it; set it to 0 to drop
straight away. The Hold Target's `drops_at` attribute shows when the drop is
due. The water then cools to it, and the kettle
holds it there; on a Stagg EKG Pro, a hold lowered to 85 °C stayed within
84.2–85.7 °C. When the hold runs out or the kettle is turned off, the
integration puts the Heat Up Target back, so the next boil, even one started
with the dial, heats to the Heat Up Target again. Lifting the kettle to pour
mid-hold keeps the Hold Target. Starting a boil from Home Assistant during a
lowered hold boils to the Heat Up Target.

Changing Heat Up Target while the kettle is holding only applies to future
boils: the kettle keeps holding where it is, and the new target is set when
the hold ends. During a boil it applies to that boil, like turning the dial.

Outside a lowered hold, Heat Up Target follows the kettle's own target, so
turning the dial still works. A Hold Target at or above the Heat Up Target
means the kettle holds at the Heat Up Target, as before. Both are kept by
Home Assistant, so lowering the hold only works while it's running.

The kettle's Hold Duration counts from the boil, so the delay and the cooling
come out of it. With a 2-minute delay, cooling from 100 °C to 85 °C takes
about another 8 minutes, so a 15-minute Hold Duration leaves only a few
minutes at 85; 30 or 45 suits a lower Hold Target better.

In automations, `water_heater.set_temperature` sets the Heat Up Target, as it
always set the kettle's target, so existing automations keep working. Set the
Hold Target with `number.set_value`; the water heater also shows it as a
`hold_temperature` attribute.

```yaml
# Boil to 100°C, then hold at 85°C
- service: water_heater.set_temperature
  target:
    entity_id: water_heater.fellow_kettle
  data:
    temperature: 100
- service: number.set_value
  target:
    entity_id: number.fellow_hold_target
  data:
    value: 85
- service: water_heater.turn_on
  target:
    entity_id: water_heater.fellow_kettle
```

If you lower the Heat Up Target below the water's current temperature
mid-boil, the kettle stays in its heating mode while the water cools, and
starts holding once the water reaches the target. The Mode sensor shows
**Cooling to target** meanwhile, and **Cooling to hold target** while the
water cools to a lower Hold Target, so neither looks like heating.

### Hold Ends

`sensor.fellow_hold_ends` shows when the current hold ends, as a countdown.
The kettle restarts its Hold Duration every time it settles back into its
hold (after a boil or reheat, after you set it down from pouring, or when you
close a menu on its display), and the countdown follows that, to within one
poll. It's empty when the kettle isn't holding. If Home Assistant restarts
mid-hold, the countdown starts from its first poll, so it can run a little
late for that hold.

The `ends_at` attribute has the end as a clock time (e.g. `23:06`). On a
dashboard, an entities card can show the time instead of the countdown:

```yaml
type: entities
entities:
  - entity: sensor.fellow_hold_ends
    format: time  # "11:06 PM" instead of "in 12 minutes"
```

### Hold Duration

`select.fellow_hold_duration` sets how long the kettle keeps the water at
temperature after a boil, with the same choices as the kettle's hold menu:
15, 30, 45 or 60 minutes. The kettle's display shows the change straight
away. A change made from the kettle's menu shows up in Home Assistant within
about a minute.

### Warming / Holding

The kettle has no separate warming mode: once a boil reaches the target, it
holds the water there for the Hold Duration. The **Warming / Holding** switch
shows that hold.

- It turns **on by itself** when a boil finishes and the kettle starts
  holding.
- Turning it **off** ends the hold early, and the kettle turns off.
- Turning it **on** yourself is refused: a hold only comes from a boil, so it
  never runs longer than the Hold Duration. To keep water warm again, start a
  new boil with Heating.

The water heater entity's warm mode follows the same rule.

### Emergency Stop

`button.fellow_emergency_stop` turns everything off. It sends `ss S_Off`,
then switches the heating and warming elements off directly, and repeats up
to three times until the kettle reports Off. Unlike the Heating switch, it
never skips a step because the kettle already says it is off, since the
heater has been seen running while the kettle reported Off. The button stays
pressable even when polling is failing.

Each press reports what happened in a notification (replaced by the next
press) and in the button's `last_result` attribute, for example:

- "Kettle was heating (S_Heat). Stop sent; it now reports Off."
- "Kettle already reported Off. Stop sent anyway, since the heater has been
  seen running while the kettle reports Off."

If the kettle still reports heating after three tries, the notification says
so and the press fails with an error. Like every Home Assistant button, its
state is the time it was last pressed, which is why it shows "2 minutes ago".

### Raw Status

`sensor.fellow_raw_status` is a diagnostic sensor that shows what the kettle
returned on the latest poll: its state is the mode and the unrounded
temperature (for example `S_Heat 74.280831 C`), and the `raw` attribute holds
the full `state` response. `raw` isn't saved to history, so use **Current
Temperature** to graph the temperature over time.

### Rapid Temperature Rise Detection

The kettle has no water-level sensor, but while it heats, the rate at which
the temperature climbs tracks how much water is in it: the same heater warms
a small amount of water, or an empty kettle, much faster than a full one.
Measured on a Stagg EKG Pro (1200 W):

| Fill | Average rise | Peak (10 s average) |
|------|--------------|---------------------|
| Nearly full (~0.9 L) | ~0.44 °C/s | ~0.5 °C/s |
| Low (~0.2 L) | ~1.25 °C/s | ~1.5 °C/s |

During a heat cycle the integration averages the temperature rise over a
10-second window, ignoring the first 20 seconds, when the reading hasn't
moved yet. If the rate goes above the threshold (default **3.0 °C/s**):

- `binary_sensor.fellow_rapid_temperature_rise` turns on. It stays on until
  the next heat cycle starts or the kettle is lifted off the base. Attributes:
  `rise_rate` (live 10 s average, empty when not heating), `triggered_rate`
  (the rate that tripped the alert), `threshold`, `auto_stop` and
  `stop_status` (`pending`, `stopped` or `failed`; empty if auto-stop is off).
- A `fellow_rapid_rise` event fires with `rate`, `threshold` and `auto_stop`.
- If **Stop heating on rapid temperature rise** is enabled (the default), the
  kettle is turned off. The kettle sometimes ignores a stop command or stops
  answering for a few seconds, so the integration keeps retrying on each poll
  until the kettle reports Off. If it is still on after 10 attempts or 60
  seconds, it gives up, fires a `fellow_rapid_rise_stop_failed` event (`rate`,
  `attempts`) and shows a persistent notification.

Detection works however the boil is started: from the Heating switch or
water heater entity, from an automation, or with the buttons on the kettle
itself. It runs on every poll, so no automation is needed, and neither is
auto-stop. It only works while Home Assistant is running. If the integration
reloads mid-boil (for example after saving these options), detection starts
again with a new 20-second grace period.

Both settings are under Settings → Devices & Services → Fellow → Configure.
The threshold can be set from 1.0 to 10.0 °C/s.

This is a heuristic, not a water sensor. The default comes from one kettle
at two fill levels; an empty kettle was not measured. The kettle's own
boil-dry protection is still the real safeguard.

The automation below is optional: it only sends a phone notification. It is
most useful with auto-stop turned off, when the alert would otherwise only
show up on the sensor:

```yaml
automation:
  - alias: "Kettle may be empty"
    trigger:
      - platform: event
        event_type: fellow_rapid_rise
    action:
      - service: notify.mobile_app_phone
        data:
          message: >
            Kettle temperature rising at {{ trigger.event.data.rate }} °C/s.
            Is there water in it?
```

### Heating Rate and Time to Target

While the kettle heats, `sensor.fellow_heating_rate` shows how fast the water
is warming, from the slope of the last minute of readings, and
`sensor.fellow_time_to_target` estimates how long until it reaches the
target, with the clock time in its `ready_at` attribute. Both are unknown
when the kettle isn't heating, for the first 15 seconds or so of a boil
(the reading stays flat while the element warms up), and once the water is
at the target or cooling toward it. The estimate assumes the current rate
holds, but the kettle slows down near the target, so it usually runs a
little long at the end.

### Kettle Settings

These read the kettle's saved settings (`prtsettings`) about once a minute,
so a change made on the kettle itself shows up too, and check each change
by reading it back. They're configuration entities, shown under
**Configuration** on the device page. One that your firmware doesn't report
is unavailable.

- **Clock Display**: Off, Digital or Analog on the idle screen. With the
  clock off, the kettle turns its backlight off after a while.
- **Display Language**: English, French, Spanish, Simplified or Traditional
  Chinese, Korean or Japanese.
- **Pre-boil**: bring the water to a boil first, then let it cool to the
  target.
- **Ready Chime**: chime when the water reaches the target.
- **Altitude**: in meters, 10 m steps. The kettle uses it to work out the
  boiling point.
- **Sync Clock**: keeps the kettle's clock on Home Assistant's local time.
  Checked once a minute and corrected when it's two or more minutes off, so
  daylight-saving changes and power cuts are handled. It's off until you
  turn it on, and Home Assistant remembers it across restarts.

### Schedule

The kettle can start a boil on its own at a set time, once or every day.
Because the kettle does it, it works even when Home Assistant is down.

- **Schedule**: Off, Once or Daily.
- **Schedule Time**: when to boil, by the kettle's clock. Turn on **Sync
  Clock** so the kettle's clock matches Home Assistant's.
- **Schedule Temperature**: what to boil to. The kettle stores whole °F, so
  °C values land on the nearest whole °F.

Each change is written straight away and checked by reading it back. For
more control (skip if the kettle isn't on its base, different times on
different days), use the [Boil at a set time](blueprints/automation/fellow/scheduled_boil.yaml)
blueprint instead.

### Brew Presets

Named temperatures, set under Configure → **Brew presets** as
`Name: temperature` separated by commas or new lines, in the kettle's unit.
The default is `Green tea: 80, White tea: 85, Oolong: 90, Pour-over: 96,
Black tea: 100` (°C). They're converted when you change the unit.

- **Brew Preset** select: picking one sets the Heat Up Target. It doesn't
  start a boil. It shows the preset matching the current target, if any.
- `fellow.heat_to` with `preset: Green tea` sets the target and boils.
- The dashboard card shows them as buttons that boil.

### Energy Saving

**Energy Saving** changes three settings at once and remembers what they
were:

- **Clock Display off.** With no clock, the kettle turns its backlight off
  after a while in standby.
- **Hold at most 15 minutes.** Holding keeps the heater cycling, which uses
  far more power than anything else. A hold already 15 minutes stays as it is.
- **Pre-boil off.**

Turning it off puts the old values back, except any you changed yourself in
the meantime. Home Assistant remembers it across restarts. Wi-Fi isn't
touched, so the kettle stays reachable.

### Sounds

**Play Chime** and **Play SOS** play the kettle's built-in tunes, handy for
finding it or as an alert. `fellow.play_sound` plays `chime`, `sos` or `rick`
from an automation.

### No Water and Boiling Point

**No Water** shows the firmware's own no-water flag (`nw` in the kettle's
status); **Rapid Temperature Rise** is the integration's separate check.
**Boiling Point** is the boiling point the kettle works out from its
Altitude setting. Both are unavailable if your firmware doesn't report them.

### Repairs

Settings → **Repairs** shows an issue when:

- the kettle hasn't answered for over an hour, or
- the kettle answers but its API returns nothing, which is what firmware
  1.2.x does.

Both clear themselves once the kettle answers normally again.

### Device Triggers

In the automation editor, pick **Device** as the trigger and choose the
kettle to get:

| Trigger | When |
|---------|------|
| Boil started | A boil begins, however it was started |
| Water ready | The boil reaches its target and the kettle starts holding |
| Lifted off the base | The kettle is lifted |
| Placed on the base | The kettle is set back down |
| Rapid temperature rise | See [Rapid Temperature Rise Detection](#rapid-temperature-rise-detection); `trigger.event.data.rate` holds the rate |

Each boil fires **Boil started** and **Water ready** once. Lifting the
kettle to pour and setting it back down makes it reheat and hold again, but
that's still the same boil. The triggers are `fellow_event` events with
`device_id` and `type`, if you'd rather use an event trigger.

### Blueprints

Ready-made automations in [`blueprints/automation/fellow`](blueprints/automation/fellow).
Import one from Settings → Automations & Scenes → Blueprints → Import
Blueprint, pasting its GitHub URL:

- [Water is ready](blueprints/automation/fellow/water_ready.yaml): run actions,
  such as a phone notification, when the water is ready.
- [Possibly empty alert](blueprints/automation/fellow/rapid_rise_alert.yaml):
  run actions on a rapid temperature rise.
- [Boil at a set time](blueprints/automation/fellow/scheduled_boil.yaml): start
  a boil at a set time on chosen days, if the kettle is on its base.

### Diagnostics

The device page shows the kettle's firmware version, re-read every few hours
in case the kettle updates itself.

Settings → Devices & Services → Fellow → ⋮ → **Download diagnostics** saves
what the integration knows: the latest `state` response, the kettle's
settings, targets, hold, dock and rapid-rise state. The kettle's address,
and any IP address, MAC address or Wi-Fi setting, is removed. Attach it to
bug reports.

## Usage

### Basic Control

```yaml
# Heat water to 95°C and start a boil
action: fellow.heat_to
target:
  entity_id: water_heater.fellow_kettle
data:
  temperature: 95
```

`fellow.heat_to` sets the Heat Up Target and starts a boil in one step. The
temperature is in the unit the kettle is set up with (°C or °F). Give
`preset: Green tea` instead of `temperature` to use a [brew preset](#brew-presets).

### Automations

**Morning Coffee**
```yaml
automation:
  - alias: "Morning Coffee"
    triggers:
      - trigger: time
        at: "07:00:00"
    conditions:
      - condition: state
        entity_id: binary_sensor.fellow_on_base
        state: "on"
    actions:
      - action: fellow.heat_to
        target:
          entity_id: water_heater.fellow_kettle
        data:
          temperature: 95
```

**Water Ready Notification**

Easiest from the automation editor (Device trigger → Water ready), or the
[Water is ready blueprint](blueprints/automation/fellow/water_ready.yaml). In
YAML, with your kettle's device id:

```yaml
automation:
  - alias: "Water Ready Notification"
    triggers:
      - trigger: device
        domain: fellow
        device_id: YOUR_KETTLE_DEVICE_ID
        type: water_ready
    actions:
      - action: notify.mobile_app_phone
        data:
          message: "Kettle water is ready!"
          title: "☕ Coffee Time"
```

**Tea at the push of a button**

With [brew presets](#brew-presets), a script needs one action:

```yaml
script:
  green_tea:
    alias: "Boil for green tea"
    sequence:
      - action: fellow.heat_to
        target:
          entity_id: water_heater.fellow_kettle
        data:
          preset: Green tea
```

### Dashboard Card

The integration includes a card, so there's no resource to add. Edit a
dashboard → Add card → **Fellow Kettle**, or:

```yaml
type: custom:fellow-kettle-card
entity: water_heater.fellow_kettle
name: Kettle   # optional
```

It shows the water temperature, mode, the Heat Up Target with − / + buttons,
"Ready in about 3 min" while boiling or "Holding for 12 more min" while
holding, your brew presets as buttons that boil, and Boil / Stop. Boil is
greyed out while the kettle is off its base. If the card doesn't appear
after updating, refresh the browser.

The built-in thermostat card works too:

```yaml
type: thermostat
entity: water_heater.fellow_kettle
name: Coffee Kettle
```

A Markdown card next to **Native Target Temperature** explains it without a
click. The note is also in the sensor's `note` attribute, but Home Assistant
only shows attributes in a collapsed section of the entity dialog.

```yaml
type: markdown
content: >
  **Native Target Temperature** is the kettle's own setting. The
  integration sets it to Heat Up Target for boils and lowers it to
  Hold Target while holding. Change those two instead.
```

## Standalone Python API

The repository includes a standalone Python API in [`examples/stagg_ekg_api.py`](examples/stagg_ekg_api.py) for use outside Home Assistant.

### Quick Start

This boils water only after you confirm the kettle has water in it.
`watch_heat_cycle()` then blocks until the boil ends. If it sees a
temperature rise too fast for a kettle with water in it (see
[Rapid Temperature Rise Detection](#rapid-temperature-rise-detection)), it
turns the kettle off, retrying until the kettle reports Off. `rise.py` has no
Home Assistant imports, so run the script from the repository root with both
folders on your path: `PYTHONPATH=examples:custom_components/fellow python boil.py`.

```python
from rise import watch_heat_cycle
from stagg_ekg_api import StaggEKGClient

kettle = StaggEKGClient(host="192.168.1.100")

if input("Did you add water to the kettle? [y/N] ").strip().lower() != "y":
    raise SystemExit("Not heating. Fill the kettle and run this again.")

kettle.heat_to_temperature(95)

result = watch_heat_cycle(
    kettle.get_state,
    stop=kettle.stop_heating,
    on_poll=lambda state, rate: print(f"{state.current_temp_c}°C"),
)
print(result.outcome)  # done, stopped, stop_failed or not_started
if result.triggered_rate is not None:
    print(f"Rose at {result.triggered_rate:.1f} °C/s: the kettle may be empty.")
```

See [examples/README.md](examples/README.md) for complete usage examples.

## Technical Details

### Kettle Information

- **Firmware:** 1.1.x (tested on 1.1.75SSP and 1.1.76SSP); 1.2.x mutes the API
- **Platform:** ESP32 (Espressif)
- **Protocol:** HTTP
- **Port:** 80
- **API:** CLI interface at `/cli?cmd=<command>`

### Temperature Control

- **Range:** 40-100°C (104-212°F)
- **Step Size:** 0.5°C per dial click
- **Internal Format:** "2C" (temperature × 2)
- **Control Method:** a direct `setsetting settempr` command, with dial
  rotation as a fallback (Configure → Temperature-setting method)

### Physical Buttons

The kettle has two buttons:
- **Button 1:** Separate button on base (opens menus)
- **Button 2:** The dial itself is pressable (wakes and starts heating)

The integration uses Button 2 for power/start operations.

### Update Frequency

- **Automatic polling:** Every 5 seconds while heating or holding; while idle, every 5 seconds by default, configurable (5–60 s) in the integration options
- **Command response:** Immediate refresh after control actions
- **Typical latency:** 1-2 seconds for commands

See [KETTLE_SPECS.md](KETTLE_SPECS.md) for complete technical documentation.

## Troubleshooting

### Kettle Not Responding

1. Verify the kettle is powered on and WiFi is enabled
2. Check the IP address hasn't changed
3. Ensure Home Assistant can reach the kettle's network
4. Try pinging the kettle: `ping 192.168.1.100`

### Kettle Updated to Firmware 1.2.x

If the kettle answers but every entity is unavailable and Repairs says its
API returns nothing, it has updated to 1.2.x. This integration can't control
it. Blocking the kettle's internet access in your router keeps it from
updating in the first place; local access keeps working.

### A Setting Shows as Unavailable

Settings entities (clock display, language, schedule and so on) are
unavailable when your firmware doesn't report that setting. If changing one
fails with "Kettle reports ... after setting it", the kettle didn't accept
the command; please open an issue with the diagnostics attached.

### Temperature Unit Mismatch

- Check integration configuration (Settings → Integrations → Stagg EKG → Configure)
- Changing units in HA updates the kettle's LCD display
- Restart integration if sync fails

### Screen Doesn't Turn On

- The integration automatically wakes the screen
- Commands may take 1-2 seconds to complete
- Check entity state updates after a moment

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

The tests need no Home Assistant install: run `python -m unittest discover
tests` from the repository root. They run on every pull request, along with
a check that every translation has the same keys as `strings.json`. Bump
`version` in `custom_components/fellow/manifest.json` in each release, to
match the release tag.

## License

This is free and unencumbered software released into the public domain. See the [LICENSE](LICENSE) file for details.

Anyone is free to copy, modify, publish, use, compile, sell, or distribute this software for any purpose, commercial or non-commercial, and by any means.

## Acknowledgments

- Built for [Fellow EKG electric kettles](https://fellowproducts.com/) (Stagg EKG, Stagg EKG+, Stagg EKG Pro, Corvo EKG)
- Uses the kettle's built-in HTTP CLI interface
- Developed and tested with firmware 1.1.75SSP and 1.1.76SSP
- Some protocol details (schedule encoding, clock and sound commands) come from
  [bramboe/stagg-ekg-plus-ha](https://github.com/bramboe/stagg-ekg-plus-ha)
- **Created with AI assistance** - This integration was developed using Claude Code

## Disclaimer

This is an unofficial integration not affiliated with Fellow Products. Use at your own risk.

---

**Enjoy your smart kettle!** ☕

If you find this integration helpful, consider starring the repository!
