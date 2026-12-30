# Button+ for Home Assistant - specification (draft 7)

Status: draft for discussion. Items marked **[Q#]** are open questions, **[verify]** are device facts not yet confirmed against real hardware.

## 1. Scope

A Home Assistant custom integration (installable through HACS, configured entirely in the UI) that owns the configuration of a Button+ v2 device and drives it over MQTT. It replaces the current `buttonplus` blueprints.

Out of scope: Button+ hardware v1, devices running ESPHome firmware, a broker of its own (it uses HA's MQTT integration).

## 2. Concepts

| Term | Meaning |
|---|---|
| Device | One Button+ (base + display module + 0-3 button bars). One config entry per device. |
| Feature | A function the user enables on a device: Home, Thermostat, Weather, Lights. Each enabled feature instance is one device page. |
| Widget | One value drawn on the screen: source + label + unit + size + slot. |
| Indicator | Status display on a Home button: a condition that drives the button's LED from HA state. Independent of the button's press action. |
| Navigation buttons | Buttons that switch to the previous / next enabled feature. Default: the two buttons next to the screen. |

## 3. Onboarding (config flow)

1. Find the device, in this order:
   - Automatic discovery by HA (mDNS/DHCP), if the firmware announces itself **[verify]**.
   - "Scan my network": the integration probes `GET /config` on each address of HA's local subnet(s) and lists every responder that has a Button+ `info` section (name, location, firmware, MAC id).
   - Manual IP or hostname.

   MQTT is not used for finding devices: its topics carry the device name but not the address. The device is identified by `info.macid`, so if its IP later changes, a rescan re-attaches it without reconfiguration.
2. Name (also used as HA device name and area suggestion).
3. Layout: read from the device config (`info.connectors`: which module sits on each of the 4 connectors). Nothing about the layout is hard-coded: display module present or not, 0-4 button bars and any connector order are all derived from the connector list, and the user only confirms what was detected. A layout counts as supported once a real config export for it exists as a test fixture (decided); until then it works but is shown as experimental. A module type code the integration does not know is refused at onboarding with a clear message asking for the config export. Button positions and the set of features that can be enabled follow from it (no display module = only button-based features and indicators).
4. The integration backs up the device's current configuration (downloadable from the device page in HA), then writes its own: broker settings, pages, display items, button labels, topics.
5. Result: an HA device with Home enabled, navigation on the display buttons, nothing else.

Reference device used for this spec: firmware `3.1.9-V2`, connectors = display + 2 bars, onboard ambient light sensor (LTR303) and temperature sensor (STS35), broker with default topic schema and HA discovery enabled. Minimum supported firmware: 3.x-V2 **[verify lower bound]**.

Prerequisite: HA MQTT integration set up; the integration pushes the same broker address/credentials to the device (user can override).

## 4. Device ownership model

The integration is the single source of truth for the device config (decided). Every options change regenerates the full device config and pushes it; live values are then sent over MQTT. On HA start, device reboot or reconnect, all current values and LED states are re-published. Manual edits in the device web UI are overwritten on the next push (a "Restore backup" action undoes the takeover).

### 4.0 Config API (confirmed on firmware 3.1.9-V2)

- `GET http://<device>/config` returns the full config as JSON, including a read-only `info` section.
- `POST http://<device>/configsave` with the same JSON minus `info` replaces the config.
- The integration always reads, modifies only the sections it owns, and posts the result, so fields it does not know about are preserved.
- The backup taken at onboarding is the unmodified GET response. It contains the broker password, so it is stored in HA's private storage and never logged.
- Not yet confirmed: authentication on these endpoints, the response of `configsave`, and whether the device needs a restart to apply **[verify]**.

### 4.1 Device config mapping (from the exported config)

| Config section | How the integration uses it |
|---|---|
| `info.connectors` | Module layout (type 3 = display, type 1 = button bar on the reference device; other type codes **[verify]**). |
| `info.sensors`, `sensors` | Onboard light and temperature sensors; offered as defaults for auto brightness and as a Home widget source. |
| `core` | Device id (topic name), location, base brightness, default colours, status bar. |
| `buttons` | One entry per button per page, id `<position>-<page>`; label, SVG icon, LED colours, long-press timing. Page 0 = shown on every page, used for navigation buttons. |
| `displayitems` | One entry per widget: page, x/y/width in % of the screen, font size, alignment, label, unit, rounding. Page 0 = shown on every page. |
| `brokers` | Broker pushed from HA's MQTT settings; default topic schema is required and switched on. |

Button icons are SVG, so features ship their own icons (e.g. thermometer up/down) and users can override them.

## 5. Pages and navigation

- Page order = order of enabled features; Home is always first.
- Navigation buttons work on every page; next/prev wrap around.
- After `inactivity timeout` (default 30 s, 0 = never) without a button press, the device returns to Home.
- Navigation buttons are reserved; all other buttons are free per page, so the same physical button can do different things on Thermostat and Lights.
- A feature can be added more than once. One feature instance controls exactly one room (one climate entity, one light target), so two rooms = two pages.

## 6. Features

### 6.1 Home

Generic, not tied to specific data types.

**Screen:** Home is the one page with a free layout (decided). Each widget has its own position, width, font size and alignment, set by dragging and resizing in the preview or by typing values, so e.g. the clock can fill the top half while small values sit below. Positions snap to a fine 5 % step to keep things aligned, and overlapping widgets are flagged. A few starter layouts are offered (e.g. "big clock + 4 values"). All other pages use fixed grid layouts.

**Widget sources:**
- Clock (time, date, weekday; format options)
- Entity state or attribute (any entity; label, unit, rounding)
- Weather condition (icon/text from a `weather` entity)
- Template (free Jinja, for anything else)

Presets (time, room temperature, outdoor temperature, weather, PM2.5, CO2, heating status) are just prefilled widgets.

**Home buttons (status display and actions):** any non-navigation button on Home can be configured with a label, a status display, a press action, or any combination — **status only**, **action only**, or **status + action**:
- **Label (optional):** static text or an entity state/attribute on the button's own display
- **Status display (optional):** condition (entity is on / equals state / numeric above-below / template) driving steady LED colour on front and/or wall, with an optional second colour for "off". No pulsing (decided). When disabled, the button emits no status LED (notifications can still light it).
- **Press action (optional):** toggle an entity (defaults to the status condition's entity when status display is enabled, or an explicit entity otherwise), run a script/scene, or jump to a feature page.

Examples:
- Status + action: "Heating" button — orange while `hvac_action == heating`, press jumps to Thermostat.
- Action only: "Goodnight" button — static label, no status LED, press runs `script.goodnight`.
- Status only: "Window" button — blue while a window sensor is open, no press action.

**Notifications:** see 7.3.

### 6.2 Thermostat

Bound to one `climate` entity.

- Screen: current temperature (large), target temperature, status text, optional PM2.5 and CO2 as plain values. Air-quality limits are signalled through notification rules (section on notifications): the Thermostat form offers to create "PM2.5 above X" / "CO2 above X" rules with a colour, so no on-screen colour change is needed (decided).
- Status is one of: Heating, Idle, Auto, Vacation, Off, Window open. Derived from `hvac_mode`, `hvac_action`, `preset_mode` and optional window sensors; see the table below.

| Status | Rule (first match wins) |
|---|---|
| Off | `hvac_mode == off` |
| Window open | attribute `window_blocked` is true, or any configured window sensor is open |
| Vacation | `preset_mode` is one of the configured vacation presets (default `away`) |
| Heating | `hvac_action == heating` |
| Auto | otherwise (heating enabled, idle) |

This matches `multisensor_heating` out of the box (modes off/heat, preset `away` = vacation, `window_blocked` attribute) and works with any other `climate` entity; the preset list and window sensors are the only knobs.
- Buttons (user assigns each to a physical button): `+`, `-` (step configurable, default 0.5), `Off/On` toggle, optional `Mode` button cycling Auto -> Vacation -> Off.
- LEDs: `+`/`-` orange while heating, Off button red while off, blue wall light while a window is open.

### 6.3 Weather

Bound to one `weather` entity, optional outdoor temperature sensor.

- Screen, two columns (Today, Tomorrow): condition, day max, night min, rain yes/no with probability or amount.
- Top line: current temperature.
- "Going to rain" = precipitation probability >= threshold (default 50 %) or amount > 0 when probability is not provided.
- Night minimum uses the twice-daily forecast when the provider has it, otherwise the daily `templow`.
- No buttons required; optional button to page further days.

### 6.4 Lights

A list of button assignments. Each assignment is one of:

- **Scenes:** 1..n scenes. One scene: press activates it. Several: each press activates the next; the button label shows the active scene name. The button LED is lit from the moment its scene is activated until another scene on the page is activated or any light in that scene changes (decided). The LED is shown only while this Lights page is on screen; on Home and other pages the same physical LED belongs to that page.
- **Light:** a light or light group. Press toggles.
- **Dim + / Dim -:** dedicated buttons (decided; no long-press ramping). Each press changes brightness by a step (default 10 %); holding repeats using the device's long-press repeat. They act on the page's dim target: one light or light group for the room.

Screen: name and brightness % of the last touched light / active scene.

## 7. General functions

### 7.1 Auto brightness

- Source: the device's onboard light sensor by default (when present), or any HA illuminance sensor (log-scale mapping between a dark and a bright level, with hysteresis), or sun elevation, or fixed times as fallback.
- One brightness channel for now (decided): a single min/max applied to the whole device. Separate levels for the main screen, the button displays and the LEDs may be added later if the firmware exposes them.
- Optional: screen fully off at night, wakes on any button press.

### 7.2 Navigation

Configurable prev/next buttons (default: display buttons). Optional direct "jump to feature" buttons via Home button actions (with or without a status display).

### 7.3 Notifications

A prioritised list of rules. Each rule:

- Trigger: entity state / numeric threshold / any `update` entity has an update / HA persistent notification exists / template
- Steady colour, which LEDs (default: all wall-facing LEDs). No pulsing (decided).
- Clearing, selectable per rule: automatically when the condition ends, or on button press (acknowledge)
- Optional text shown in a Home widget slot ("notification line")

When several rules are active the highest priority wins.

### 7.4 Firmware updates

- Source: `GET https://backend.button.plus/firmware/list` (must be sent with header `Content-Type: application/json`; without it the server answers 415). Polled once a day and on demand.
- Each entry has `Version`, `Date`, `Stable`, `PSRAM`, `Description` (release notes), `FirmwareType`.
- Candidate releases for a device: `PSRAM` equals the device's `info.psram` (hardware V2 builds carry the `-V2` suffix and `PSRAM: true`), and `Stable` is true unless the user opts into unstable builds.
- An update is available when the newest candidate's version is higher than `info.firmware` (numeric comparison of the dotted part). A device already on a newer build than the list offers shows as up to date.
- Exposed as a standard HA `update` entity per device: installed version, latest version, release notes. It therefore shows up in HA's Updates list and can drive a notification rule (7.3) on the display itself.
- Detection only in the first version. Installing from HA is added once the device's update trigger is known **[verify]**.

## 8. Entities exposed in HA

Per device: active page (`select`), brightness (`number`), one `event` entity per button (press, long press), connectivity (`binary_sensor`), "Push config" and "Restore backup" (`button`), firmware (`update`, see 7.4). These let users build extra automations without touching MQTT.

## 9. Configuration UI

- Onboarding (section 3) uses the standard HA config flow.
- Everything else is a custom sidebar panel "Button+" (decided), built with Lit and bundled with the integration, talking to it over a websocket API.
- Panel layout: device picker, page strip (enabled features in order, reorder, add/remove), and for the selected page a live preview of the screen and of every button (label, icon, LED colour) in the device's real module arrangement.
- Home page: free placement, drag and resize in the preview (see 6.1); clicking a widget or button opens its settings (widget source/label/formatting; button label, independent status display section, and press action section).
- Feature pages: fixed layout, the user picks entities and clicks a button in the preview to assign a function to it.
- General tab: brightness, navigation buttons, inactivity timeout, notification rules.
- Changes are previewed immediately and written to the device on "Apply".

## 10. Delivery

- New repo `kuch4r/ha-buttonplus`, HACS custom repository (decided; blueprints retired once it reaches parity), with unit tests and an end-to-end test against a simulated device (HA + Mosquitto in Docker).
- Milestones: (1) onboarding, config push, navigation, brightness, panel shell with preview; (2) Home editor + indicators + notifications; (3) Thermostat, Weather; (4) Lights.

## 11. Open questions

See chat.
