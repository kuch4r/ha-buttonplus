# Button+ for Home Assistant

Home Assistant integration that configures [Button+](https://button.plus) displays and drives them over MQTT: a configurable Home screen, Thermostat, Weather and Lights pages, auto brightness, navigation, LED notifications and firmware update discovery.

**Status: active development.** Milestones 1–3 are implemented (onboarding, config push, navigation, auto brightness, Home editor, separated button status/actions, LED notifications, Thermostat and Weather pages); Milestone 4 (Lights) is next. Work follows [`docs/PLAN.md`](docs/PLAN.md).

- [`docs/SPEC.md`](docs/SPEC.md): what the integration does
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): how it is built
- [`docs/REVIEW.md`](docs/REVIEW.md): independent architecture review

## Development

```bash
python3.14 -m venv .venv && .venv/bin/pip install -r requirements_dev.txt
.venv/bin/ruff check . && .venv/bin/pytest
npm ci && npm run typecheck && npm test && npm run build   # panel bundle -> custom_components/buttonplus/frontend/
```

The panel bundle is not committed; the release workflow builds it into `buttonplus.zip`, which HACS installs.
