"""Panel websocket API: admin-only commands; apply is refused for a stale revision."""

from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.buttonplus.runtime.applier import ApplyError
from tests.common import centred_clock
from tests.test_display import ENTITY_SETTINGS, entry, settings  # noqa: F401

APPLY = "custom_components.buttonplus.runtime.applier.Applier.async_apply"
SETTINGS = {
    "general": {"inactivity_timeout": 60},
    "home": {
        "widgets": [
            {"id": "clock", "source": "clock", "x": 0, "y": 0, "width": 100, "fontsize": 5, "align": "center"}
        ]
    },
}


async def _call(client, command: str, **data):
    await client.send_json_auto_id({"type": f"buttonplus/{command}", **data})
    return await client.receive_json()


async def _apply(client, config_entry, body: dict, revision: int):
    return await _call(
        client, "settings/apply", entry_id=config_entry.entry_id, settings=body, revision=revision
    )


@pytest.mark.parametrize(
    ("command", "data"),
    [
        ("devices", {}),
        ("device/status", {"entry_id": "x"}),
        ("settings/get", {"entry_id": "x"}),
        ("settings/validate", {"entry_id": "x", "settings": {}}),
        ("settings/apply", {"entry_id": "x", "settings": {}, "revision": 0}),
        ("preview/subscribe", {"entry_id": "x"}),
    ],
)
async def test_every_command_is_admin_only(
    hass: HomeAssistant,
    entry,  # noqa: F811
    hass_ws_client,
    hass_read_only_access_token,
    command,
    data,
) -> None:
    client = await hass_ws_client(hass, hass_read_only_access_token)
    msg = await _call(client, command, **data)
    assert not msg["success"]
    assert msg["error"]["code"] == "unauthorized"


async def test_devices_lists_each_device(hass: HomeAssistant, entry, hass_ws_client) -> None:  # noqa: F811
    msg = await _call(await hass_ws_client(hass), "devices")
    assert msg["result"] == [
        {
            "entry_id": entry.entry_id,
            "title": "Kitchen",
            "macid": "btn_918274",
            "host": "192.0.2.10",
            "firmware": "3.1.9-V2",
            "online": True,
            "connectors": entry.data["connectors"],
        }
    ]


async def test_device_status(hass: HomeAssistant, entry, hass_ws_client) -> None:  # noqa: F811
    msg = await _call(await hass_ws_client(hass), "device/status", entry_id=entry.entry_id)
    assert msg["result"] == {
        "state": entry.runtime_data.display.state.machine.state,
        "online": True,
        "revision": 1,
        "applied_revision": 1,
        "warnings": [],
        "problems": [],
    }


async def test_unknown_device(hass: HomeAssistant, entry, hass_ws_client) -> None:  # noqa: F811
    msg = await _call(await hass_ws_client(hass), "settings/get", entry_id="nope")
    assert msg["error"]["code"] == "not_found"


async def test_settings_get_returns_the_draft_and_its_revision(
    hass: HomeAssistant,
    entry,  # noqa: F811
    hass_ws_client,
    settings,  # noqa: F811
) -> None:
    msg = await _call(await hass_ws_client(hass), "settings/get", entry_id=entry.entry_id)
    assert msg["result"] == {"settings": settings, "revision": 1}


async def test_validate_reports_problems_and_malformed_settings(
    hass: HomeAssistant,
    entry,  # noqa: F811
    hass_ws_client,
) -> None:
    client = await hass_ws_client(hass)
    wide = {"home": {"widgets": [{**SETTINGS["home"]["widgets"][0], "x": 50}]}}
    msg = await _call(client, "settings/validate", entry_id=entry.entry_id, settings=wide)
    assert msg["result"] == {"problems": [{"code": "widget_overflow", "ref": "home/clock"}]}
    msg = await _call(client, "settings/validate", entry_id=entry.entry_id, settings={"general": {}})
    assert msg["error"]["code"] == "invalid_settings"


async def test_apply_saves_the_draft_and_applies_it(
    hass: HomeAssistant,
    entry,  # noqa: F811
    hass_ws_client,
) -> None:
    with patch(APPLY) as apply:
        msg = await _call(
            await hass_ws_client(hass),
            "settings/apply",
            entry_id=entry.entry_id,
            settings=SETTINGS,
            revision=1,
        )
    assert msg["result"] == {"revision": 2}
    apply.assert_awaited_once()
    store = entry.runtime_data.store
    assert store.draft.to_dict()["general"]["inactivity_timeout"] == 60
    assert store.draft_generation == 2


async def test_a_stale_revision_is_rejected(hass: HomeAssistant, entry, hass_ws_client) -> None:  # noqa: F811
    with patch(APPLY) as apply:
        msg = await _call(
            await hass_ws_client(hass),
            "settings/apply",
            entry_id=entry.entry_id,
            settings=SETTINGS,
            revision=0,
        )
    assert msg["error"]["code"] == "stale_revision"
    apply.assert_not_awaited()
    assert entry.runtime_data.store.draft_generation == 1


async def test_settings_with_problems_are_not_applied(
    hass: HomeAssistant,
    entry,  # noqa: F811
    hass_ws_client,
) -> None:
    wide = {"home": {"widgets": [{**SETTINGS["home"]["widgets"][0], "x": 50}]}}
    with patch(APPLY) as apply:
        msg = await _apply(await hass_ws_client(hass), entry, wide, 1)
    assert msg["error"]["code"] == "invalid_settings"
    apply.assert_not_awaited()


async def test_a_failed_apply_keeps_the_saved_draft(
    hass: HomeAssistant,
    entry,  # noqa: F811
    hass_ws_client,
) -> None:
    with patch(APPLY, side_effect=ApplyError("Apply failed: unreachable")):
        msg = await _call(
            await hass_ws_client(hass),
            "settings/apply",
            entry_id=entry.entry_id,
            settings=SETTINGS,
            revision=1,
        )
    assert msg["error"]["code"] == "apply_failed"
    assert entry.runtime_data.store.draft_generation == 2
    assert msg["error"]["translation_placeholders"]["revision"] == 2


async def test_preview_pushes_a_page_model_when_the_draft_or_time_changes(
    hass: HomeAssistant,
    entry,  # noqa: F811
    hass_ws_client,
    freezer,
) -> None:
    client = await hass_ws_client(hass)
    msg = await _call(client, "preview/subscribe", entry_id=entry.entry_id)
    assert msg["success"]
    event = (await client.receive_json())["event"]
    assert event["connectors"] == [0, 3, 1, 1]
    assert [(i["width"], i["value"]) for i in event["items"]] == [(100, centred_clock("07:05"))]

    narrow = {"home": {"widgets": [{**SETTINGS["home"]["widgets"][0], "width": 50}]}}
    with patch(APPLY):
        await client.send_json_auto_id(
            {
                "type": "buttonplus/settings/apply",
                "entry_id": entry.entry_id,
                "settings": narrow,
                "revision": 1,
            }
        )
        event = (await client.receive_json())["event"]
        assert [(i["width"], i["value"]) for i in event["items"]] == [(50, centred_clock("07:05", 50))]
        assert (await client.receive_json())["success"]

    freezer.move_to("2026-12-12 07:06:00+00:00")
    async_fire_time_changed(hass)
    event = (await client.receive_json())["event"]
    assert [(i["width"], i["value"]) for i in event["items"]] == [(50, centred_clock("07:06", 50))]


async def test_preview_ends_when_the_device_reloads(
    hass: HomeAssistant,
    entry,  # noqa: F811
    hass_ws_client,
) -> None:
    client = await hass_ws_client(hass)
    assert (await _call(client, "preview/subscribe", entry_id=entry.entry_id))["success"]
    await client.receive_json()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    msg = await client.receive_json()
    assert not msg["success"]
    assert msg["error"]["code"] == "unloaded"


@pytest.mark.parametrize("settings", [ENTITY_SETTINGS])
async def test_preview_follows_entity_changes(
    hass: HomeAssistant,
    entry,  # noqa: F811
    hass_ws_client,
) -> None:
    """There is no clock here, so only the entity change can push the new value."""
    client = await hass_ws_client(hass)
    assert (await _call(client, "preview/subscribe", entry_id=entry.entry_id))["success"]
    assert [i["value"] for i in (await client.receive_json())["event"]["items"]] == ["--"]
    hass.states.async_set("sensor.outdoor", "4.46")
    await hass.async_block_till_done()
    assert [i["value"] for i in (await client.receive_json())["event"]["items"]] == ["4.5"]


TEMPLATE = "{{ states('sensor.t') | float }}"
TEMPLATE_SETTINGS = {
    **ENTITY_SETTINGS,
    "home": {
        "widgets": [
            {**ENTITY_SETTINGS["home"]["widgets"][0], "source": "template", "options": {"template": TEMPLATE}}
        ]
    },
}


@pytest.mark.parametrize("settings", [TEMPLATE_SETTINGS])
async def test_a_failing_template_is_a_status_warning(
    hass: HomeAssistant,
    entry,  # noqa: F811
    hass_ws_client,
) -> None:
    hass.states.async_set("sensor.t", "oops")
    await hass.async_block_till_done()
    msg = await _call(await hass_ws_client(hass), "device/status", entry_id=entry.entry_id)
    assert msg["result"]["warnings"] == [{"code": "template_error", "ref": TEMPLATE}]
    assert msg["result"]["problems"] == []
