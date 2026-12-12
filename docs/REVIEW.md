# Review: Button+ for Home Assistant, ARCHITECTURE draft 1 vs SPEC draft 6

## Verdict: rework (targeted)

Keep the shape: pure core, compiler, desired-state diff, raw-dict config handling, test pyramid.
Rework sections 3 (feature interface), 4 (data flows / runtime) and 5 (device decisions) before any code. They assume inputs are entity states, outputs are static slots, and the device is a passive sink. The spec and the firmware contradict all three.

Tags: **[V]** = checked against a source in this review (listed at the end). **[I]** = my inference, not confirmed.

## Blockers

### B1. Inputs are modelled as "a set of entity ids"; half the spec is not entity state
- **Wrong:** `dependencies(cfg) -> set[str]` plus `StateSnapshot` cannot express: Jinja templates (widgets, indicator conditions, notification triggers), weather forecasts, persistent notifications, "any `update` entity" (a domain, not a list), the clock, and anything time-based.
- **Why:** Forecasts are not in entity state; they come from `weather.get_forecasts` or a subscription **[V]**. The current blueprint already does this and listens to `persistent_notification` triggers, not states **[V]**. Templates need HA's template engine and its own dependency tracking, so "core has no HA imports" fails for them **[I]**.
- **Change:** Replace `dependencies` with `requirements(cfg) -> Requirements` holding: entity ids, domains, templates, forecast requests (entity, daily/twice_daily), persistent notifications, time granularity. HA glue resolves each into a plain `Inputs` object (states, rendered template results, forecast lists, notification list, `now`). Templates are rendered in glue with `async_track_template_result`; the core only sees the result string. Features stay pure.

### B2. Page tracking as designed will drift, and navigation dies with HA
- **Wrong:** Navigation buttons live on page 0 and switching is HA-driven. A press on `button/<pos>-0/pushbutton` carries no page, so HA must keep its own "current page", which is runtime-only.
- **Why:** HA restart, device reboot, a page change from the web UI or a lost QoS 0 `page/set` all desynchronise it. After that every press is routed to the wrong feature. The blueprint avoided this by reading the page from the button id (`<pos>-<page>`) **[V]**. With HA or the broker down, the wall panel cannot even change page.
- **Firmware facts:** `page/set` accepts a number, `next`, `previous`, `first`; a button can publish to its own `page/set`; display buttons page natively unless a button config exists for them (3.1.2-V2 release note) **[V]**. A page state publish exists in firmware 2.x per forum reports and event type 6 "page status" in the old integration **[V, old firmware]**.
- **Change:** Make device-side navigation the default, not a "later optimisation". HA subscribes to the device's page state topic and treats it as truth. As a second source, every press on a page-specific button corrects the tracked page from its id. Inactivity return and "jump to feature" stay HA-driven. Confirm the state topic on 3.1.9-V2 first (open question 1).

### B3. No apply state machine: config push races the render loop
- **Wrong:** "POST /configsave -> device reconnects -> runtime clears the cache" assumes the device reboots and that HA sees it. Neither is confirmed, and no retain plus QoS 0 means anything published in the gap is lost for good.
- **Why:** Failure modes: publishing with the new SlotMap to a device still running the old config; publishing before the device has resubscribed; a second Apply during the first; Store saved but push failed (settings and device diverge); HA restart in the middle.
- **Change:** One explicit per-device state machine: `offline -> syncing -> live -> applying -> verifying -> syncing`. Publisher is paused outside `live`/`syncing`. Apply holds a lock, pushes, polls `GET /config` until it answers and matches, then swaps SlotMap and does a throttled full publish. Persist two generations: draft and last-applied (with a hash). Never mark applied before verification.

### B4. Outputs that change over time or by layer have no place in the model
- **Wrong:** `render -> dict[slot, value]` per feature, one flat differ. The spec needs pulsing LEDs, alternating notification colours, notification LEDs overriding feature LEDs, a notification line inside a Home widget, and screen-off at night.
- **Why:** (a) Two writers per slot with no arbitration (thermostat "blue wall light" vs a notification on the same LED). (b) LED topics are per `<pos>-<page>` button id, so one physical LED is a different slot on every page **[V]**. (c) The only documented effect primitive is the general wall LED effect (`ambient`, `flash` 500 ms, `glow`) which is independent of and added to per-button colours; I found no per-LED pulse **[V, docs for fw 1.12+]**. HA-driven pulsing means 1-2 publishes per LED per second forever, which the debounce/diff design does not allow for and an ESP32 may not tolerate **[I]**.
- **Change:** Add a compositor in the core: layers base (feature) < indicator < notification < night-off, keyed by physical output, then mapped to per-page slots. Add `now` to inputs and a "next wake-up time" to the render result so time-driven output is testable. Decide pulsing after the device test; prefer the wall LED effect topic for notifications.

### B5. Pushing "HA's broker settings" to the device is not implementable as written
- **Wrong:** The architecture has no component for it, and the config entry holds only host, macid, device id (no broker override, which the spec requires).
- **Why:** HA's MQTT entry often points at `core-mosquitto`, `localhost` or `127.0.0.1`, which the device cannot resolve **[I]**. Reading another integration's entry data is not a public API **[I]**. The device config also has a websocket port (9001, or 1884 on HA OS) **[V]**. Replacing the `brokers` section deletes the user's other brokers; the factory default is the public Button+ broker **[V]**, so leaving it means default-schema traffic may also go there **[I]**.
- **Change:** Config flow step "Broker for the device": prefill from HA where possible, require an address reachable from the device, store it in the entry. Add/update exactly one broker with a fixed id; leave others, and warn about the public one. Verify by waiting for the device's first MQTT message before finishing the flow.

## Major

### M1. Device's own HA MQTT discovery will create a duplicate device
The reference device has HA discovery enabled. The architecture never says what the compiler does with that flag. Left on, HA shows a second device (MQTT integration) with its own page, brightness and button entities **[I]**. Recommend: compiler switches discovery off and the integration is the only entity source; clean up the stale MQTT device or tell the user.

### M2. "No retain, proven by the blueprints" is not what the blueprints do
The blueprints publish values, LEDs and brightness with `retain: true`; only `page/set` is unretained **[V]**. So no-retain is a new, unproven behaviour whose correctness depends entirely on detecting device reboot, which the architecture describes only as "availability/first message after silence". Recommend: pick the concrete signal (LWT/availability topic if it exists, else HTTP poll plus `info` uptime); add a slow periodic full refresh to heal lost QoS 0 messages; on first run clear the retained topics the blueprints left behind, or the device gets stale values on every reconnect.

### M3. Press handling needs a pipeline and optimistic state
- Owners today: navigation or one feature. The spec also has: acknowledge by button, wake screen on any press, Home indicator actions, `event` entities. Recommend an ordered chain: wake (consumes the press) -> acknowledge -> navigation -> feature/indicator, with events always fired.
- Thermostat `+` pressed three times within the service round trip computes all three from the same stale snapshot and loses steps. Same for held Dim buttons. Recommend: dimming uses relative `light.turn_on(brightness_step_pct)`; thermostat keeps a pending target in `local`, shown immediately, sent debounced, dropped when state confirms.
- `SetLocal` only from `on_press` is not enough: "LED lit while the last activated scene is still in effect" and "last touched light" need local state to change on state events. Add `on_state_change(...) -> list[Action]` or let `render` return local updates. The scene rule itself is undefined (HA scene state is only a timestamp); the spec needs a definition.
- Press payload is not pinned: the blueprint accepts `click`, `shortpress`, `short_press`, `single`; Node-RED nodes use `shortpress`/`longpress` **[V]**. Hold-repeat behaviour (`longdelay`/`longrepeat`) is unknown.
- Acks are runtime-only, so every acknowledged notification returns after an HA restart or reload. Persist them (rule id + trigger instance).

### M4. Drift check will produce false repairs
"Re-read and compare with the expected one" compares against device-normalised JSON. Firmware rewrites config on upgrade (2.0 and 3.0 both migrated the structure) and adds defaults **[V]**. Recommend comparing only owned fields after normalisation, defined as `compile(settings, layout, device_config) == device_config`. Also define the detached state: after "Restore backup" the integration must stop publishing and stop raising repairs.

### M5. Backup lifecycle
- Spec: downloadable from the device page. Architecture: never sent to the panel, no HTTP view. One of them must change. Recommend an authenticated admin-only `HomeAssistantView`, not diagnostics (diagnostics must be redacted).
- Removing and re-adding the entry would back up the integration's own config over the original. Key the backup by macid, never overwrite, delete only explicitly.
- `async_remove_entry` must delete both Stores.

### M6. Things the device cannot do over MQTT as assumed
- PM2.5/CO2 "colour by threshold": default-schema display item topics are label, value, unit, svg only **[V, Node-RED topic table]**. Colour is config, and config writes are banned from the render loop. Either drop it, encode it in an SVG, or use an LED.
- Three brightness channels (spec 7.1) vs one `brightness/set` in the blueprint; separate event types 24/25/27 exist **[V]**, default-schema topic names for them on 3.x unknown. Spec 8 exposes a single `number`; manual vs auto priority is undefined.
- Fonts: release notes for 1.12 list a limited symbol set, and fewer glyphs for large sizes **[V]**. Polish characters are not in that list. A big weekday or status text may not render. The compiler needs a glyph check or transliteration per font size; unknown for 3.x.
- Firmware 3.0.1 fixed "reboot on empty MQTT message" and "reboot on malformed SVG" **[V]**. Clearing a value with an empty payload and pushing user SVGs are therefore risky; validate SVGs before sending and avoid empty payloads until tested.
- A 1.12.3 hotfix addressed reboots with more than about 20 display items **[V]**. "Render all pages" plus full resync needs a publish rate limit from day one, not "measured in milestone 2".

### M7. HA lifecycle gaps
- Startup: rendering at entry setup publishes `unknown` for most entities. Start the publisher at `async_at_started`; define how unknown/unavailable is drawn.
- MQTT: `manifest.dependencies` must include `mqtt`, which does not guarantee the MQTT entry is set up **[V]**. Use `mqtt.async_wait_for_mqtt_client`, raise `ConfigEntryNotReady`, and resync on broker reconnect, not only on device reconnect **[I]**.
- Device offline at setup: `ConfigEntryNotReady` is the documented default **[V]**, but a wall panel that is briefly off should not lose its entities. Cache the layout in the entry and finish setup offline.
- Panel, static path and websocket commands are per integration, not per entry: register in `async_setup`, remove the panel when the last entry unloads **[V]**. The architecture lists them next to per-entry code without saying so.
- Unload must cancel the minute clock, inactivity timer, debounce, forecast refresh and any pulse timer. Use `entry.runtime_data` and `entry.async_on_unload` **[V, runtime-data rule]**.
- IP change: spec promises re-attach by macid. Architecture has no path. Add a reconfigure flow and update the host from discovery (`_abort_if_unique_id_configured(updates=...)`).
- Entity renames/removal: settings hold entity ids. Add a repair issue for missing entities; `validate(cfg, layout)` has no registry access so cannot report them.

### M8. Panel claims that do not hold
- "The panel contains no layout or feature logic" conflicts with drag, resize, 5 % snap and overlap flags (a websocket round trip per mouse move) and with the listed "feature forms". Accept geometry in the frontend as tested pure functions; backend `validate` stays authoritative.
- `preview` is one-shot; a live preview needs a subscription command.
- No concurrency control on `settings/apply` (two tabs). Add a revision number.
- Every command needs `@websocket_api.require_admin`; `require_admin` on the panel only hides the menu entry **[I]**.
- Missing commands: device status (online, draft vs applied, problems), backup download, discovery/rescan.

### M9. Layout support cannot be tested as claimed
"Any combination, nothing hard-coded" with one reference device. Type codes already differ: the old integration has display = 2, the spec's V2 device reports 3 **[V]**. A community report shows button numbers follow connector position (display on connector 2 uses buttons 2 and 3) **[V, v1 era]**. Recommend: support exactly the layouts for which a real `info` export exists as a fixture; mark the rest experimental and refuse unknown type codes with a clear error.

## Minor

- Missing files: `diagnostics.py` (redact broker and Wi-Fi secrets), `repairs.py`, `strings.json`/`translations`, `entity.py` base, `hacs.json`, `quality_scale.yaml` optional, CI with hassfest and HACS validation.
- Translations: status texts and weekday names drawn on the device need a language source (`hass.config.language`) injected into the core; panel strings need their own files.
- Use `Store(version, minor_version)` with `_async_migrate_func`; do not build a second migration system in `core/settings.py`.
- Firmware list: one shared daily fetch for all entries, not per device. Verified: 415 without the header; list tops out at 3.1.8-V2 while the reference device runs 3.1.9-V2, so "newer than list = up to date" is exercised today; lowest V2 build listed is 3.1.2-V2, a natural minimum **[V]**.
- Subnet scan should be a progress step with a cap on subnet size.
- Clock published by HA freezes on a wrong time when HA is down; a blank is better than a wrong clock. Check for a native clock item.
- Service calls from presses should carry a `Context` so the logbook attributes them.
- Committed bundle plus "up-to-date check" is fragile across Node versions; building in the release workflow is simpler.
- Device HTTP API is unauthenticated plain HTTP and returns the broker password to anyone on the LAN. Not fixable here; document it and use a dedicated broker user.

## Testability

- Pure core is test-first friendly once B1 and B4 make time and non-state inputs explicit. Today clock, pulsing, hysteresis and debounce need wall time.
- `fake_device.py` encodes guesses. Tests against it prove self-consistency only. Before milestone 1, run a throwaway probe script on the real device and commit its captures (config export, MQTT trace of boot, press, hold, page change, configsave) as fixtures. The fake is then built from fixtures.
- Hard to test as designed: `DeviceRuntime` (does everything; split into publisher, press router, apply state machine, input collector, each with injected clock), template handling, preview calibration "against photos", drag/resize in jsdom (needs a browser-based component test).
- Milestone 1 is too wide (onboarding + push + navigation + brightness + panel with preview). Slice it: onboard and back up; push a fixed Home page; navigation; then the panel.

## Simpler alternatives

- Device-side navigation (B2) removes the press round trip and most page-tracking code.
- Wall LED effect topic for notifications removes per-page LED fan-out and HA-driven pulsing.
- Keep `Feature` as a plain internal protocol for four known classes; drop `buttonplus/catalog` and any dynamic registry. Ship icons as static frontend assets.
- Discovery: before a subnet scan, try the device's MQTT discovery/announce messages to learn that a device exists, then resolve it by hostname. HA manifests support `mqtt` and `dhcp` matchers (from memory, not re-checked here).
- Render-all-pages is fine and simpler than per-page dependency tracking; keep it, add the rate limit.

## Open questions only a real device can answer

1. Does 3.1.9-V2 publish the active page (topic, payload, retained?), also for web UI and native display-button changes?
2. `POST /configsave`: response body, validation errors, does it reboot, how long until MQTT is back, does it need auth?
3. Is there an availability/LWT topic, with or without HA discovery enabled? What is published at boot?
4. After reboot, which page is active, and are values for non-visible pages kept when published before a page switch?
5. Exact press payloads for click, long press, hold-repeat and release; units of `longdelay`/`longrepeat`.
6. Does a page-0 button at a position override, merge with or get overridden by a page-N button at the same position (label, LED, press topic)?
7. Is per-LED pulse available in the default schema? Is the wall LED effect topic present, and which effects?
8. Default-schema topics for the three brightness channels; does brightness 0 switch the backlight fully off, and do presses still publish?
9. Does an empty payload clear a value safely on 3.1.x-V2? Maximum payload and SVG size over MQTT?
10. Limits: display items, pages, buttons per page, label length before clipping or reboot.
11. Glyph coverage per font size (Polish diacritics, degree sign, arrows); do x/y/width/font size render as the preview assumes?
12. Maximum sustained publish rate before lag or reboot (full resync burst).
13. Connector type codes for every module; button numbering for other connector orders and for no display module.
14. Does `GET /config` expose Wi-Fi credentials? Does the device announce mDNS or a recognisable DHCP hostname (`btn_xxxxxx`)?
15. With HA discovery switched off in the pushed config, are the old discovery topics cleared?
16. Is there a native clock display item or only the status bar?
17. Does the device keep running sensors (`sensors` section) topics after the takeover, and on which topics?

## Sources checked

- Button+ firmware list (`backend.button.plus/firmware/list`, fetched live): versions, release notes, 415 without header.
- Button+ docs: "Using the LEDs" (docs/96), "Connecting with MQTT Broker" (docs/146), "Using and scaling SVGs" (docs/159), blog posts on firmware 2.0 and 3.0.
- `kuch4r/ha-blueprints` Button+ blueprints: topics, retain flags, page derivation, forecasts, persistent notifications.
- `koenhendriks/ha-button-plus` (archived): `/config`, `/configsave`, event types, connector types.
- `nielseulink/buttonplus-nodered` README: default-schema topic table and press payloads.
- Tweakers Button+ forum threads: `page/set` values, page 0, button numbering.
- HA developer docs: quality scale rules, custom panels, manifest, weather entity, test-before-setup.
