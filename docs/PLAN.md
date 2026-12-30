# Button+ for Home Assistant - implementation plan (draft 2)

Companion to `SPEC.md` and `ARCHITECTURE.md`.

## Working rules

- Test first: each step begins with the failing test named in the "Test first" column, then the smallest code that passes it, then refactor.
- One step = one small PR (target under ~300 changed lines), green CI, mergeable on its own. The integration stays loadable after every step.
- Lowest test level that can express the behaviour: pure core test > HA integration test > end-to-end.
- Fixtures come from the real device: the captured `GET /config` response (credentials replaced) is the base fixture for all compiler and client tests.
- Each milestone ends with a checklist run on the real device by the owner; findings become new steps before the next milestone starts.

## Milestone 0 - Skeleton

| # | Step | Test first |
|---|---|---|
| 0.1 | Repo scaffold: `custom_components/buttonplus` (manifest, empty `async_setup_entry`), `hacs.json`, ruff, pytest, CI (ruff, pytest, hassfest, HACS check) | Integration loads in the HA test harness |
| 0.2 | Sanitised device config fixture + loader helper | Fixture loads and contains no credentials |

## Milestone 0.5 - Device probe (owner runs it once on the real device)

| # | Step | Test first |
|---|---|---|
| P.1 | `tools/probe_device.py`: read-only captures (config, MQTT trace of boot, presses, hold, page changes, retained topics) | Script unit-tested against a recorded session; secrets redacted in output |
| P.2 | Probe part 2, with explicit confirmation: `configsave` round trip of the unchanged config with timing, burst-rate test, test page with glyph table | Same |
| P.3 | Commit captures as fixtures; settle every [probe] decision in `ARCHITECTURE.md`; update spec | Fixture loader tests |

## Milestone 1a - Onboard and back up

| # | Step | Test first |
|---|---|---|
| 1.1 | `core/layout.py`: connectors -> Layout | Reference capture; unknown type code refused with a clear error |
| 1.2 | `device_client.get_config()` | Parses capture; timeout, non-JSON, non-Button+ raise typed errors |
| 1.3 | `device_client.save_config()` | Posts body without `info`; non-2xx raises |
| 1.4 | `fake_device.py` HTTP part, from captures | Client round trip against the fake |
| 1.5 | `store.py`: backup keyed by macid, never overwritten | Re-onboarding keeps the original backup; nothing in logs or diagnostics |
| 1.6 | Config flow: manual host | Entry with `macid`; cannot-connect, not-a-Button+, already-configured |
| 1.7 | Config flow: broker step | Prefill; unreachable-looking addresses (localhost, add-on hostnames) rejected |
| 1.8 | `discovery.py` bounded subnet scan + flow step with progress | Finds the fake; subnet size cap; hides configured devices; host updated for known macid |
| 1.9 | Setup with device offline, MQTT not ready | Entities unavailable but present; `ConfigEntryNotReady` only for missing MQTT |
| 1.10 | Backup download view, diagnostics, entry removal cleanup | Admin-only; secrets redacted; stores deleted |

## Milestone 1b - Push a fixed Home page

| # | Step | Test first |
|---|---|---|
| 1.11 | `core/settings.py` + Store with draft/applied and HA migration hook | Round trip; default = Home with a clock |
| 1.12 | `core/topics.py` | Topics and payloads equal the captures |
| 1.13 | Compiler skeleton: owned fields replaced, the rest preserved | Unknown fields in the capture survive |
| 1.14 | Compiler: one owned broker, HA discovery off, other brokers kept | Golden file; warning for the public broker |
| 1.15 | Compiler: pages, display items, limits | Golden file "Home only"; overflow reported by `validate` |
| 1.16 | Owned-field comparison (drift) | Firmware-added defaults do not count as drift |
| 1.17 | `core/apply_state.py` | Transition table incl. failure at each step, second apply while applying |
| 1.18 | `runtime/applier.py` | Against the fake: push, verify, promote; failure leaves "applied" untouched |
| 1.19 | `core/output.py` diff + `runtime/publisher.py` (rate limit, paused outside live/syncing) | Only changes published; nothing sent while applying; burst is throttled |
| 1.20 | Fake device MQTT part; reboot/reconnect detection -> resync | Fake reboot triggers one full throttled publish |
| 1.21 | Clock on Home end to end (`now` + `next_wakeup`) | Fixed `now`; one publish per minute |
| 1.22 | Stale retained topic cleanup on apply | Topics of removed slots are cleared |
| 1.23 | Repair issue for drift + detached state after restore | Fix flow pushes again; detached publishes nothing |

## Milestone 1c - Navigation, brightness, entities, firmware

| # | Step | Test first |
|---|---|---|
| 1.24 | Navigation: nav press -> `page/set` (HA-driven paging, probe-confirmed) | Next/previous wrap; page 0 buttons stay reserved |
| 1.25 | `runtime/page_tracker.py` | Page from what HA set, confirmed by `page/state`; re-asserted after resync |
| 1.26 | `core/presses.py` pipeline skeleton + `press_router.py` | Order wake > ack > navigation > feature; event entity always fires |
| 1.27 | Inactivity return to Home | Fixed clock; press restarts; 0 disables |
| 1.28 | `core/brightness.py` (single channel) | Log mapping, hysteresis, sun and time modes |
| 1.29 | Brightness wiring, night-off and wake-on-press | Lux change publishes; first press after screen-off only wakes |
| 1.30 | Entities: `event` per button, page `select` (connectivity exists since 1.9) | Per entity |
| 1.30b | Brightness `number` (needs 1.29) | Per entity |
| 1.31 | `core/firmware.py` | Captured release list: PSRAM filter, stable filter, version compare, device ahead of list |
| 1.32 | `update` entity, one shared daily fetch | Required header sent; server error keeps last state |

## Milestone 1d - Panel shell

| # | Step | Test first |
|---|---|---|
| 1.33 | Websocket: `devices`, `device/status`, `settings/get`, `validate`, `apply` with revision | Admin-only on every command; stale revision rejected |
| 1.34 | Websocket: `preview/subscribe` | Pushes a new page model when the draft or inputs change |
| 1.35 | Frontend scaffold, panel added with the first entry, release build | Panel removed with the last entry |
| 1.36 | `bp-device-preview` | Renders captured layouts from a page model |
| 1.37a | `general.navigation`: configurable previous/next buttons (default: the display buttons) | Compiled on page 0 and routed; a button missing from the layout is a problem and falls back to the display buttons |
| 1.37b | General tab: navigation buttons, timeout, brightness; status banner | Forms emit settings; apply errors shown |
| 1.38 | End-to-end smoke in Docker | Onboard, page with the device button, clock visible |
| 1.R | Real-device checklist | |

## Milestone 2 - Home, indicators, notifications

| # | Step | Test first |
|---|---|---|
| 2.1 | `features/base.py`; compiler iterates pages | A dummy feature produces display items and slots |
| 2.2 | `core/requirements.py`, `inputs.py`, `runtime/input_collector.py` (states, domains) | Only required entities trigger a render; debounce; publishing starts after HA start |
| 2.2b | Input collector: templates, persistent notifications | Template result changes trigger a render; template error becomes a problem |
| 2.2c | `core/compositor.py` | Layer priority per physical LED; mapping to per-page slots |
| 2.2d | `core/glyphs.py` + static text validation | Undrawable characters transliterated or reported |
| 2.3 | Home: widget model and `plan` (position, width, font, align) | Golden file; out-of-screen and overlap reported by `validate` |
| 2.4 | Widget source: entity state/attribute | Value, unit, rounding, unavailable placeholder |
| 2.5 | Widget source: clock | Formats; minute tick publishes once |
| 2.6 | Widget sources: weather condition, template | Rendered values; template errors shown as a problem, not a crash |
| 2.7 | Indicators: conditions | on / equals / above-below / template truth table |
| 2.8 | Indicators: LED output and button label | Colour, front/wall, off colour |
| 2.9 | Home button press actions (independent of status display: status only, action only, or both) | Toggle, run script/scene, jump to page; action-only button (`condition=None`) emits no LED layer |
| 2.10 | Notifications: rule evaluation and priority | Highest priority wins; auto-clear |
| 2.11 | Notifications: acknowledge on press (persisted), update and persistent-notification triggers | Ack survives restart; clears until the condition re-triggers |
| 2.12 | Notification text widget | Active rule's text appears in its slot |
| 2.13 | Panel: Home editor - geometry functions, then drag/resize | Unit tests for snap/overlap; browser component test for drag |
| 2.13b | Repair issue for missing/renamed entities | Removed entity raises the issue |
| 2.14a | Panel: Home widget inspector, starter layouts | Form tests; starter layouts pass backend validation |
| 2.14b | Panel: Home button inspector (separate Label, Status display, and Action sections) | Form tests for status only, action only, and status + action |
| 2.15 | Panel: notification rules editor | Form tests |
| 2.16a | Input collector: forecast subscription (moved from 3.5), finest kind the provider offers: hourly, else twice-daily, else daily | Each provider kind; provider without forecasts; entity that loads later |
| 2.16b | Weather widget forecast summary: max temperature, rain, wind on one line, next 12 h | Hourly window; twice-daily and daily fallbacks; rain with and without probability |
| 2.16c | Panel: weather "Show" field, starter layout with the summary | Form tests; starter layout passes backend validation |
| 2.17 | Panel: HA entity picker with domain filters; attribute picked from the entity's attributes | Form tests |
| 2.R | Real-device checklist | Preview vs photo of the device; LED behaviour |

## Milestone 3 - Thermostat and Weather

| # | Step | Test first |
|---|---|---|
| 3.1 | Thermostat status derivation | Truth table from the spec, incl. `multisensor_heating` states |
| 3.2 | Thermostat `plan` + `render` (temps, status, PM2.5, CO2 thresholds) | Golden file; rendered slots |
| 3.3 | Thermostat presses: +, -, off/on, mode cycle, optimistic pending target | Three fast presses = three steps; pending dropped on confirm; clamped |
| 3.4 | Thermostat LEDs | Heating, off, window open |
| 3.5 | (Done in 2.16a: forecast subscription) | |
| 3.6 | Weather `plan` + `render` (today/tomorrow, max, night min, rain) | Rain rule with and without probability |
| 3.7 | Panel: Thermostat and Weather forms, add/remove/reorder pages, same feature twice | Form tests; two thermostat pages compile to two device pages |
| 3.R | Real-device checklist | |

## Milestone 4 - Lights

| # | Step | Test first |
|---|---|---|
| 4.1 | Scene button: single and cycle, active-scene label | Local state advances; action list |
| 4.2 | Light toggle button + LED | Reflects light state |
| 4.3 | Dim +/- with relative steps, repeat while held | `brightness_step_pct` actions; repeat events from captures |
| 4.4 | Lights screen (last touched light / active scene) | Rendered slots |
| 4.5 | Panel: Lights form (assign by clicking buttons in the preview) | Form tests |
| 4.6 | Docs, README, migration notes from the blueprints, first release | Full end-to-end scenario |
| 4.R | Real-device checklist | |
