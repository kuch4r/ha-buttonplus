"""Firmware updates: the newest matching release from backend.button.plus versus the device."""

import json
from datetime import datetime
from pathlib import Path

import pytest

from custom_components.buttonplus.core.firmware import (
    Release,
    latest,
    latest_version,
    parse_releases,
    version_key,
)

RELEASES = parse_releases(json.loads((Path(__file__).parents[1] / "fixtures/firmware/list.json").read_text()))


def _release(version: str, *, stable: bool = True, psram: bool = True, day: int = 1) -> Release:
    return Release(version, datetime.fromisoformat(f"2026-07-{day:02d}T00:00:00+00:00"), stable, psram, "")


def test_captured_list_parses() -> None:
    assert len(RELEASES) == 23
    first = RELEASES[0]
    assert (first.version, first.stable, first.psram) == ("3.1.8-V2", True, True)
    assert first.notes.startswith("- Improved rendering")


def test_psram_devices_only_get_v2_builds() -> None:
    assert latest(RELEASES, psram=True).version == "3.1.8-V2"
    assert latest(RELEASES, psram=False).version == "3.1.7"


def test_unstable_builds_only_when_opted_in() -> None:
    releases = [_release("3.1.8-V2", day=1), _release("3.2.0-V2", stable=False, day=2)]
    assert latest(releases, psram=True).version == "3.1.8-V2"
    assert latest(releases, psram=True, unstable=True).version == "3.2.0-V2"


def test_newest_is_by_date_not_by_version_string() -> None:
    """1.081 came before 1.11: dotted parts compare as numbers, so date decides what is newest."""
    assert latest([_release("1.081", day=1), _release("1.11", day=2)], psram=True).version == "1.11"


def test_no_candidate() -> None:
    assert latest([], psram=True) is None
    assert latest_version("3.1.9-V2", [], psram=True) == "3.1.9-V2"


@pytest.mark.parametrize(
    ("version", "key"),
    [("3.1.9-V2", (3, 1, 9)), ("3.0", (3, 0)), ("1.081", (1, 81)), ("v3.1", None), ("", None)],
)
def test_version_key(version: str, key: tuple[int, ...] | None) -> None:
    assert version_key(version) == key


def test_an_older_device_is_offered_the_newest_release() -> None:
    assert latest_version("3.1.6-V2", RELEASES, psram=True) == "3.1.8-V2"


def test_a_device_ahead_of_the_list_is_up_to_date() -> None:
    assert latest_version("3.1.9-V2", RELEASES, psram=True) == "3.1.9-V2"


def test_trailing_zeros_compare_equal() -> None:
    assert latest_version("3.1.0-V2", [_release("3.1-V2")], psram=True) == "3.1.0-V2"


def test_unparsable_versions_offer_nothing() -> None:
    assert latest_version("custom", RELEASES, psram=True) == "custom"
    assert latest_version("3.1.6-V2", [_release("nightly")], psram=True) == "3.1.6-V2"


def test_malformed_entries_are_skipped() -> None:
    good = {"Version": "3.1.8-V2", "Date": "2026-06-25T18:57:32+02:00", "Stable": True, "PSRAM": True}
    data = [good, {"Version": 3}, {"Version": "3.0", "Date": "soon", "Stable": True, "PSRAM": True}, "junk"]
    assert [r.version for r in parse_releases(data)] == ["3.1.8-V2"]
    assert parse_releases({"not": "a list"}) == []
    assert parse_releases([{**good, "FirmwareType": 1}]) == []
