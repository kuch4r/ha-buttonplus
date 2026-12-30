# Button+ for Home Assistant

Home Assistant integration that configures [Button+](https://button.plus) displays and drives them over MQTT: a configurable Home screen, Thermostat, Weather and Lights pages, auto brightness, navigation, LED notifications and firmware update discovery.

**Status:** Milestones 1–4 are implemented (onboarding, config push and backup/restore, navigation, auto brightness, Home editor with separated button status/actions, LED notifications, Thermostat, Weather, and Lights pages). Work follows [`docs/PLAN.md`](docs/PLAN.md).

- [`docs/SPEC.md`](docs/SPEC.md): what the integration does
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): how it is built
- [`docs/REVIEW.md`](docs/REVIEW.md): independent architecture review

## Installation

1. Add this repository as a custom **Integration** repository in HACS and install **Button+**.
2. Restart Home Assistant.
3. Add the **Button+** integration in **Settings -> Devices & Services** and complete device onboarding.
4. Open the **Button+** sidebar panel to configure Home widgets, buttons, notifications, and feature pages (Thermostat, Weather, Lights), then click **Apply**.

## Migrating from Button+ Blueprints

This integration owns the device's HTTP configuration and MQTT topics (`page/set`, `brightness/set`, `displayitem/.../set`, and `button/.../led/.../set`).

Before applying a configuration to a device that was previously driven by Button+ blueprints or custom MQTT automations:

1. **Back up automatically:** Onboarding saves a snapshot of the device's original configuration; you can revert at any time with the **Restore backup** button entity.
2. **Disable old Button+ automations** in **Settings -> Automations & Scenes** — especially:
   - Page navigation / return-to-home automations (otherwise they publish `page/set 1` right after navigation presses and snap the display back to Home).
   - Auto-brightness automations (otherwise they overwrite `brightness/set` after `sensor/sens2` updates).
   - Thermostat, weather, and lights blueprint automations (otherwise they publish conflicting `displayitem` and button LED colors).
3. **Apply from the Button+ panel:** Configure your Home screen and feature pages in the **Button+** panel and click **Apply** to push the compiled layout to the device.

## Development

```bash
python3.14 -m venv .venv && .venv/bin/pip install -r requirements_dev.txt
.venv/bin/ruff check . && .venv/bin/pytest
npm ci && npm run typecheck && npm test && npm run build   # panel bundle -> custom_components/buttonplus/frontend/
```

The panel bundle is not committed; the release workflow builds it into `buttonplus.zip`, which HACS installs.
