# Button+ for Home Assistant

Home Assistant integration that configures [Button+](https://button.plus) displays and drives them over MQTT: a configurable Home screen, Thermostat, Weather and Lights pages, auto brightness, navigation, LED notifications and firmware update discovery.

**Status: under construction.** Nothing is usable yet. Work follows the step-by-step plan in [`docs/PLAN.md`](docs/PLAN.md).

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
