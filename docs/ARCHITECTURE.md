# Button+ for Home Assistant - high-level architecture (draft 2)

Companion to `SPEC.md`. Domain: `buttonplus`. Repo: `kuch4r/ha-buttonplus`.
Draft 2 incorporates the independent review (`REVIEW.md`); section 11 maps each finding to its resolution.

**[probe]** marks a decision that depends on device behaviour not yet observed. Each has a default and a fallback, and is settled by the device probe (section 9) before the code that depends on it is written.

## 1. Principles

1. **Pure core, thin glue.** All decisions (compiled device config, what each output shows, what a press does) are pure Python with no Home Assistant imports. Time is always an input (`now`), never read from a clock.
2. **One source of truth.** The integration's settings model. Device config, MQTT output and panel preview are derived from it by the same code.
3. **Desired state, not events.** The core computes the full desired output; a differ publishes changes. Resync = clear the "last sent" cache.
4. **The device is an active peer.** It reboots and can be edited behind our back. It does not switch pages itself (probe): HA sets the page, and the device confirms it on `page/state`. The device is the truth for "is my config still there"; HA is the truth for content and the current page.
5. **Fixed feature set.** Home, Thermostat, Weather, Lights implement one internal protocol. No dynamic plugin registry.
6. **Unknown device fields survive.** Device config is a raw dict; only owned fields are replaced.

## 2. Components

```
custom_components/buttonplus/
  core/                       # no HA imports
    settings.py               # dataclasses: DeviceSettings, General, PageSettings, NotificationRule
    layout.py                 # info.connectors -> Layout; rejects unknown module type codes
    plan.py                   # PagePlan: display items, button faces, named slots
    compiler.py               # (settings, Layout, raw config, broker) -> raw config + SlotMap; limits; owned-field comparison
    requirements.py           # Requirements: entities, domains, templates, forecasts, persistent notifications, time granularity
    inputs.py                 # Inputs: states, template results, forecasts, notifications, now, language
    compositor.py             # layers per physical output: feature < indicator < notification < night-off
    output.py                 # DesiredOutput, diff -> list[Publish], next_wakeup
    topics.py                 # default-schema topics and payloads (only place that knows them)
    presses.py                # press pipeline: wake -> acknowledge -> navigation -> feature/indicator
    actions.py                # CallService, SetPage, SetLocal, Acknowledge
    apply_state.py            # apply/sync state machine (pure transitions)
    navigation.py brightness.py notifications.py firmware.py glyphs.py
    features/ base.py home.py thermostat.py weather.py lights.py
  device_client.py            # HTTP: get_config, save_config, probe
  discovery.py                # zeroconf/dhcp hooks + bounded subnet scan
  runtime/
    __init__.py               # DeviceRuntime: owns the parts below, stored in entry.runtime_data
    input_collector.py        # resolves Requirements into Inputs (state tracking, template tracking, forecast subscription, minute tick)
    publisher.py              # rate-limited MQTT publisher, paused unless state allows
    press_router.py           # MQTT button messages -> core press pipeline -> action executor
    applier.py                # drives apply_state: push, verify, swap SlotMap, resync
    page_tracker.py           # current page from device state topic and from page-specific button ids
  store.py                    # settings (draft + applied), acks, backup
  config_flow.py              # onboarding, broker step, reconfigure
  repairs.py diagnostics.py entity.py
  websocket_api.py panel.py backup_view.py
  event.py select.py number.py binary_sensor.py button.py update.py
  strings.json translations/
frontend-src/                 # TypeScript + Lit + Vite; bundle built in the release workflow
tests/
  core/  ha/  fixtures/device/   # fixtures are captures from the real device
  fake_device.py              # built from the captures, not from assumptions
tools/probe_device.py         # capture script run against a real device
```

## 3. Feature interface

```python
class Feature(Protocol):
    type: str
    def validate(self, cfg, layout, env) -> list[Problem]     # env: known entities, glyph table, limits
    def requirements(self, cfg) -> Requirements
    def plan(self, cfg, layout) -> PagePlan                    # static, compiled into device config
    def render(self, cfg, inputs, local) -> RenderResult       # slot values, LED layers, local updates, next_wakeup
    def on_press(self, cfg, press, inputs, local) -> list[Action]
```

- **Inputs, not entity ids.** `Requirements` lists entities, whole domains (e.g. all `update` entities), templates, forecast requests (entity + daily/twice-daily), persistent notifications and the time granularity needed. The input collector resolves them with HA's own mechanisms (state tracking, `async_track_template_result`, forecast subscription) into a plain `Inputs` object. Templates are rendered by HA glue; the core only sees result strings.
- **Local state can change on state events too**: `render` may return local updates (e.g. "active scene no longer in effect", "last touched light").
- **Optimistic state.** Thermostat keeps a pending target (`pending_target` / `pending_range` with base values) in `local`: shown immediately, sent on press, dropped once the climate state confirms, diverges externally, or becomes unavailable. Dimming uses relative `brightness_step_pct`, so repeated presses never work from a stale value.
- **Home buttons (status vs action).** Each Home button configuration (`Indicator`) stores an optional `label` / `label_entity`, an optional status display (`condition: Condition | None`, `color`, `off_color`, `sides`), and an independent `action: PressAction`. Setting `condition = None` gives an action-only button that emits no indicator LED layer while still compiling onto Home, showing its label, and executing its press action.
- **Compositor.** Features, indicators and notifications never write an LED directly. They emit layers for a *physical* output (button position + front/wall). The compositor resolves priority (feature < indicator < notification < night-off) and maps the winner onto the per-page slots the device exposes.
- **Time-driven output** (clock, timeouts): `render` receives `now` and returns `next_wakeup`; the runtime schedules exactly one timer. Tests pass a fixed `now`.

## 4. Runtime state machine

One per device, pure transitions in `core/apply_state.py`:

```
offline -> syncing -> live -> applying -> verifying -> syncing -> live
                        \-> detached (after "Restore backup": no publishing, no repairs)
```

- The publisher only sends in `syncing` (throttled full publish) and `live` (diffs).
- **Apply** holds a per-device lock: save draft -> `POST /configsave` -> poll `GET /config` until the device answers and its owned fields match -> wait for the device on MQTT -> swap SlotMap -> `syncing`. Only then is the draft promoted to "applied". Failure at any point leaves "applied" untouched and reports the problem to the panel.
- Settings are stored as two generations: `draft` (what the panel edits) and `applied` (what the device runs, with a hash).
- **Drift check** compares owned fields only: `compile(applied, layout, device_config) == device_config`. Firmware-added defaults therefore never raise a repair.
- **Device reboot / broker reconnect** -> `syncing`. The firmware has no availability/LWT topic (probe), so detection is the HTTP poll plus the first MQTT message after silence (sensors publish every 10 s). A slow periodic full refresh heals lost messages either way.

## 5. Data flows

**State change:** HA event -> input collector (debounced) -> `render` all pages + general functions -> compositor -> diff -> rate-limited publish. All pages are kept current so page switches are instant.

**Press:** MQTT button message -> page tracker corrects the page from the button id when it is page-specific -> pipeline, first match consumes:
1. wake (screen was off): consume, restore brightness
2. acknowledge (a notification with press-to-clear is active)
3. navigation
4. feature / indicator action

An `event` entity fires for every press regardless. Service calls carry an HA `Context` so the logbook attributes them. Every press restarts the inactivity timer.

## 6. Device communication decisions

| Topic | Decision | Fallback |
|---|---|---|
| Values, labels | HA publishes to default-schema `.../set` topics. Only label, value, unit and SVG can change at runtime; colours and positions are config. | - |
| Page switching | **HA-driven** (probe: the firmware does not switch pages itself). A navigation press publishes `page/set` with the target page; inactivity return and jump actions use the same path. Paging needs HA running. | - |
| Current page | HA knows the page it set; the device confirms on `page/state` after every `page/set` (probe). Re-asserted after resync. | - |
| Retain | Retained for values, LEDs and brightness, exactly as the working blueprints do; never for `page/set`. Stale retained topics from an older compiled config and from the blueprints are cleared on apply. | - |
| Empty payloads | Never sent (firmware has rebooted on them); a single space clears a field. **[probe]** | - |
| Publish rate | Rate-limited queue from day one; limit set from probe measurements. | Conservative default (10 msg/s). |
| LED pulsing / alternating | Not supported (decided): LEDs show steady colours only. | - |
| Clock | Native clock/status bar item if the firmware has one, else HA publishes each minute. **[probe]** | HA publish; blanked when HA shuts down cleanly. |
| HA MQTT discovery on the device | Switched off by the compiler; this integration is the only source of entities. User is told about the leftover MQTT device at onboarding. | - |
| Broker | Config-flow step "Broker for the device": address reachable from the device (prefilled, not assumed), port, credentials; stored in the entry. Compiler adds/updates exactly one broker with a fixed id and leaves others in place, warning if the public Button+ broker is configured. Onboarding finishes only after the device's first MQTT message arrives. | - |
| SVG | Validated (well-formed, size limit) before it is put into a config or payload. | - |
| Config writes | Read-modify-write, only on apply/onboarding/repair. | - |

## 7. Home Assistant integration details

- `manifest.dependencies: ["mqtt", "http", "websocket_api"]`; setup waits for the MQTT client and raises `ConfigEntryNotReady` if it is missing.
- Device offline at setup: setup still completes using the layout cached in the entry; entities exist and are unavailable.
- Publishing starts at `async_at_started`, so restored states are present. `unknown`/`unavailable` render as a defined placeholder.
- Websocket commands are registered once in `async_setup`. The panel (and its static path, once) is added with the first loaded entry and removed when the last entry unloads. `frontend` is not a hard dependency: without it, or without a built bundle, there is no panel and the integration still works.
- Everything timed (minute tick, inactivity, debounce, forecast refresh, wake-ups) is registered through `entry.async_on_unload`. Runtime lives in `entry.runtime_data`.
- IP change: discovery updates the host of the entry with the matching `macid`; a reconfigure flow allows manual change.
- Missing or renamed entities referenced in settings raise a repair issue.
- Language for texts drawn on the device comes from `hass.config.language` via `Inputs`. `glyphs.py` checks every static text against the font's character set and transliterates what the device cannot draw. **[probe]**
- Diagnostics redact broker and Wi-Fi secrets.

## 8. Persistence

- Config entry: host, `macid`, device id, cached layout, broker settings for the device.
- `Store` settings (`version`/`minor_version` with HA's migration hook): draft, applied + hash, revision counter.
- `Store` runtime state that must survive restart: notification acknowledgements (rule id + trigger instance), per-page local state.
- `Store` backup: keyed by `macid`, written once and never overwritten by re-onboarding; downloadable through an authenticated admin-only HTTP view; deleted only explicitly or with the entry. Never logged.
- `async_remove_entry` deletes all stores of the entry.

## 9. Device probe (before milestone 1 code)

`tools/probe_device.py` is run by the owner against the real device and writes a capture folder that is committed as test fixtures: config export, MQTT trace of boot, short press, long press, hold, page change (button, web UI, `page/set`), `configsave` round trip with timing, retained topics, and a burst-rate test. It answers the open questions in `REVIEW.md` and settles every **[probe]** item. The fake device is then written to reproduce those captures.

### Results on 3.1.9-V2 (captures in `tests/fixtures/device/captures/3.1.9-V2/`)

| Question | Answer |
|---|---|
| Press payloads (Q5) | `button/<pos>-<page>/pushbutton` with `{"event_type": ...}`. Short: `click`, `release`, `shortpress`. Long/hold: `click`, `longpress` repeated (first after about 0.9 s, then about every 20 ms), `release`; no `shortpress`. |
| Page (Q1) | `page/state` echoes every `page/set`. The firmware never switches pages on its own (owner-confirmed), and a page change in the web UI publishes nothing. Pages are numbered from 1; page 0 items and buttons show on every page. |
| Availability (Q3) | None. After boot the device publishes non-retained `.../state` topics for labels, LEDs and display items. |
| Sensors (Q17) | `sensor/<sensorid>` every `interval` seconds (10 s in the reference config). |
| Brightness (Q8) | `brightness/set` -> `brightness/state`. |
| HA discovery (Q15 partly) | With `hassdiscovery` on, the device publishes retained `homeassistant/.../config` for events, LED lights, display-item texts, page number (min 1) and sensors. |
| Not answered (probe is read-only) | `configsave` behaviour (Q2), limits and burst rate (Q10, Q12), empty payloads (Q9), page-0/page-N overlap (Q6), glyphs (Q11). The applier verifies every push by reading `/config` back, and the first real push is logged to settle Q2. |

The capture was taken with the owner's blueprints running; topics such as `displayitem/buttonplus/...` and `page/set` right after a press came from them, not from the firmware. Onboarding tells the user to disable those blueprints.

## 10. Panel and websocket API

All commands are admin-only (`require_admin` on each command, not only on the panel).

`devices`, `device/status` (state machine state, draft vs applied, problems), `settings/get`, `settings/validate`, `settings/apply` (with revision; a stale revision is rejected), `preview/subscribe` (live page models for the current draft), `discovery/scan`, backup download via HTTP view.

Split of responsibility: the backend is authoritative for validation and for what is compiled. The frontend owns interaction geometry (drag, resize, snap, overlap hints) as small pure functions with their own unit tests, and draws the page model it receives. Icons ship as static frontend assets.

## 11. Testing strategy

| Level | Tooling | Covers |
|---|---|---|
| Core unit | plain pytest, fixed `now` | compiler (golden files), features, compositor, diff, press pipeline, state machine, brightness, notifications, firmware, glyphs |
| HA integration | `pytest-homeassistant-custom-component`, MQTT mock, `aioclient_mock` | config flow, each runtime part separately with an injected clock, entities, websocket API, store migrations, repairs |
| Fake device | built from probe captures | HTTP endpoints, press payloads, page state, reboot behaviour |
| Frontend unit | `vitest` | geometry functions, forms emit settings |
| Frontend component | browser-based (Playwright component tests) | drag/resize in the Home editor |
| End-to-end | Docker: HA + Mosquitto + fake device process | onboarding to working pages; nightly and pre-release |
| Real device | owner-run checklist per milestone | probe items, preview vs reality |

## 12. Review findings and resolutions

| Finding | Resolution |
|---|---|
| B1 inputs are not only entity state | `Requirements`/`Inputs`, input collector (section 3) |
| B2 page drift, navigation dies with HA | Planned device-side navigation; the probe showed the firmware cannot switch pages itself, so paging is HA-driven and HA tracks the page it set (section 6, section 9 results) |
| B3 apply races render loop | State machine, draft/applied, verify before promote (section 4) |
| B4 layered and time-driven outputs | Compositor, `now` + `next_wakeup`; steady LED colours only (sections 3, 6) |
| B5 broker push | Explicit broker step, one owned broker, verify by first message (section 6) |
| M1 duplicate MQTT device | Discovery switched off by the compiler |
| M2 retain | Retained like the blueprints, stale topics cleared, periodic refresh |
| M3 press pipeline, optimistic state, acks | Sections 3, 5, 8. Scene "still in effect" rule decided, see below |
| M4 false drift repairs | Owned-field comparison, detached state (section 4) |
| M5 backup lifecycle | Section 8 |
| M6 device limits | Runtime changes limited to label/value/unit/SVG; glyph check; SVG validation; rate limit. Spec changes needed, see below |
| M7 HA lifecycle | Section 7 |
| M8 panel | Section 10 |
| M9 layouts | Supported = layouts with a real capture as fixture; unknown type codes are refused with a clear message. Spec change needed |
| Minor items | Adopted, except "MQTT-based discovery", kept as a probe question |

### Spec changes this forces (owner decisions)

1. **Air quality colour by threshold** (decided): not drawn on screen. Limits are ordinary notification rules with a numeric threshold; the Thermostat form offers to create them. No extra architecture needed.
2. **Pulsing LEDs** (decided): none. LEDs are steady colours only; with several active notifications the highest priority wins.
3. **"Any configuration"** (decided): the code derives everything from the connector list. A layout is declared supported only once a real config export for it exists as a test fixture; other layouts of known module types are experimental, and unknown module type codes are refused with a clear message.
4. **Scene LED "still in effect"** (decided): lit until another scene on the page is activated or any light in the scene changes, and only while that Lights page is showing. This is the normal case for the compositor: a feature layer applies to its own page's slots only.
5. **Brightness channels** (decided): one channel for now. `core/brightness.py` returns a single level; separate screen/button-display/LED levels are a later extension.
