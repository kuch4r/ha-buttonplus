# Agent notes

Home Assistant custom integration `buttonplus` for Button+ displays. Product contract: `docs/SPEC.md`; design: `docs/ARCHITECTURE.md`; work order: `docs/PLAN.md` (one small test-first PR per step).

## Layout
- `custom_components/buttonplus/core/`: pure logic, no Home Assistant imports. Time is passed in as `now`.
- Everything else in `custom_components/buttonplus/` is thin HA glue.
- `tests/core/`: plain pytest for the core. `tests/` top level: HA integration tests.
- `tests/fixtures/device/`: real device captures with credentials replaced. Never commit real secrets.

## Verify
```bash
.venv/bin/ruff check . && .venv/bin/pytest          # Python 3.14 venv, HA 2026.10 test harness
npm run typecheck && npm test && npm run build       # panel (frontend-src/, TypeScript + Lit, no decorators)
```
- `e2e/run.sh`: Docker smoke (HA + Mosquitto + `e2e/fake_device.py`): onboard, apply, clock, paging. Runs nightly; run it before a release. Bump `HA_VERSION` in `e2e/docker-compose.yml` with the test harness.
- The built bundle is not committed; releases ship it in `buttonplus.zip`.
- `strings.json` must be copied to `translations/en.json` after edits.
- Panel tests (vitest) use `tests/fixtures/preview/*.json` (page models) and `tests/fixtures/settings/default.json`, both built by the core; `tests/core/test_preview.py` and `test_settings.py` fail when they go stale.
