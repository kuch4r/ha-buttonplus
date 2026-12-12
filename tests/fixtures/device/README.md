# Device captures

Real `GET /config` responses. Before committing, replace credentials with `REDACTED` and addresses with documentation IPs (192.0.2.x); `tests/test_fixtures.py` fails on leftover credentials.

| File | Firmware | Connectors (1-4) |
|---|---|---|
| `reference_3.1.9-V2.json` | 3.1.9-V2 | type 0, display (3), bar (1), bar (1) |

## MQTT captures

`captures/<firmware>/<scenario>.jsonl`: one message per line (`t` seconds since start, `topic`, `payload`, `retain`), recorded by `tools/probe_device.py`. Only this device's topics are kept, addresses use 192.0.2.x. Load them with `tests.common.load_capture`.
