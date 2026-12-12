#!/usr/bin/env bash
# End-to-end smoke: start HA + Mosquitto + fake device, run the smoke, always tear down.
# Needs Docker and a Python with aiohttp and paho-mqtt (the dev .venv has both).
set -euo pipefail
cd "$(dirname "$0")"
PYTHON="${PYTHON:-$(cd .. && pwd)/.venv/bin/python}"
compose() { docker compose -f docker-compose.yml "$@"; }
trap 'status=$?; [ $status -ne 0 ] && { compose logs homeassistant fakedevice | tail -n 200 || true; }; compose down -v; exit $status' EXIT
compose up -d
"$PYTHON" smoke.py
