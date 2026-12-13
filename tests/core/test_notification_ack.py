"""Press-to-clear rules: latch on a new trigger instance, clear on acknowledgement, re-trigger."""

from datetime import UTC, datetime

import pytest

from custom_components.buttonplus.core.inputs import EntityState, Inputs, Notification
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.notifications import (
    Notice,
    acknowledge,
    advance,
    instances,
    pending_ack,
    shown_rule,
)
from custom_components.buttonplus.core.render import render
from custom_components.buttonplus.core.settings import (
    Condition,
    DeviceSettings,
    General,
    HomeSettings,
    NotificationRule,
)
from custom_components.buttonplus.core.topics import Topics
from tests.common import load_device_config

LAYOUT = parse_layout(load_device_config("reference_3.1.9-V2")["info"])
TOPICS = Topics("btn_kitchen")
DOOR = Condition("on", "binary_sensor.door")
DOOR_RULE = NotificationRule("door", DOOR, clear="press")
UPDATE_RULE = NotificationRule("fw", Condition("update"), clear="press")
HA_RULE = NotificationRule("ha", Condition("notification"), clear="press")


def _door(state: str) -> Inputs:
    return Inputs(states={"binary_sensor.door": EntityState(state, {})})


def _updates(**versions: str) -> Inputs:
    return Inputs(
        states={f"update.{e}": EntityState("on", {"latest_version": v}) for e, v in versions.items()}
    )


def _notes(*ids: str) -> Inputs:
    return Inputs(notifications={i: Notification(i, None, "x") for i in ids})


def _run(rule: NotificationRule, *steps: Inputs | str) -> dict[str, Notice]:
    """Advance through inputs; "ack" acknowledges the rule."""
    notices: dict[str, Notice] = {}
    for step in steps:
        notices = acknowledge(notices, rule.id) if step == "ack" else advance((rule,), notices, step)
    return notices


def _pending(rule: NotificationRule, *steps: Inputs | str) -> bool:
    return _run(rule, *steps)[rule.id].pending


def test_a_new_trigger_makes_the_rule_pending() -> None:
    assert _pending(DOOR_RULE, _door("off")) is False
    assert _pending(DOOR_RULE, _door("off"), _door("on")) is True


def test_it_stays_shown_after_the_trigger_ends_until_acknowledged() -> None:
    assert _pending(DOOR_RULE, _door("on"), _door("off")) is True
    assert _pending(DOOR_RULE, _door("on"), _door("off"), "ack") is False


def test_acknowledged_it_stays_clear_until_the_condition_re_triggers() -> None:
    assert _pending(DOOR_RULE, _door("on"), "ack", _door("on")) is False
    assert _pending(DOOR_RULE, _door("on"), "ack", _door("off"), _door("on")) is True


def test_an_unknown_input_keeps_the_state() -> None:
    """A restart restores states as unavailable first; that must not re-trigger an acked rule."""
    assert _pending(DOOR_RULE, _door("on"), "ack", _door("unavailable"), _door("on")) is False
    assert _pending(DOOR_RULE, _door("on"), "ack", Inputs(), _door("on")) is False


def test_an_unavailable_entity_keeps_an_attribute_rule_acknowledged() -> None:
    rule = NotificationRule(
        "heat", Condition("equals", "climate.x", attribute="hvac_action", value="heating"), clear="press"
    )
    heating = Inputs(states={"climate.x": EntityState("heat", {"hvac_action": "heating"})})
    gone = Inputs(states={"climate.x": EntityState("unavailable", {})})
    assert _pending(rule, heating, "ack", gone, heating) is False


def test_a_new_update_version_re_triggers_an_installed_one_does_not() -> None:
    assert _pending(UPDATE_RULE, _updates(a="1.0"), "ack", _updates(a="1.0")) is False
    assert _pending(UPDATE_RULE, _updates(a="1.0"), "ack", _updates(a="1.1")) is True
    assert _pending(UPDATE_RULE, _updates(a="1", b="2"), "ack", _updates(b="2")) is False
    assert _pending(UPDATE_RULE, _updates(a="1"), "ack", _updates(a="1", b="2")) is True


def test_an_update_loading_its_versions_does_not_re_trigger() -> None:
    loading = Inputs(states={"update.a": EntityState("off", {"latest_version": None})})
    unavailable = Inputs(states={"update.a": EntityState("unavailable", {})})
    assert _pending(UPDATE_RULE, _updates(a="1.0"), "ack", loading, unavailable, _updates(a="1.0")) is False
    assert _pending(UPDATE_RULE, _updates(a="1.0"), "ack", loading, _updates(a="1.1")) is True
    assert _run(UPDATE_RULE, _updates(a="1.0"), _updates(a="1.1"))["fw"].seen == {"update.a@1.1"}


def test_a_new_persistent_notification_re_triggers_a_dismissed_one_does_not() -> None:
    assert _pending(HA_RULE, _notes("x", "y"), "ack", _notes("y")) is False
    assert _pending(HA_RULE, _notes("x"), "ack", _notes("x", "z")) is True


def test_instances() -> None:
    assert instances(UPDATE_RULE, _updates(a="1.2")) == {"update.a@1.2"}
    assert instances(HA_RULE, _notes("n")) == {"n"}
    assert instances(DOOR_RULE, _door("on")) == {"on"}
    assert instances(DOOR_RULE, _door("off")) == frozenset()
    assert instances(DOOR_RULE, _door("unknown")) is None
    template = NotificationRule("t", Condition("template", template="{{ x }}"), clear="press")
    assert instances(template, Inputs()) is None
    assert instances(template, Inputs(templates={"{{ x }}": "on"})) == {"on"}


def test_auto_rules_keep_no_state_and_removed_rules_are_forgotten() -> None:
    auto = NotificationRule("auto", DOOR)
    assert advance((auto,), {"gone": Notice(True)}, _door("on")) == {}


def test_a_pending_press_rule_is_shown_and_takes_the_ack() -> None:
    rules = (DOOR_RULE, NotificationRule("auto", Condition("on", "light.x")))
    notices = _run(DOOR_RULE, _door("on"), _door("off"))
    assert shown_rule(rules, _door("off"), notices) == DOOR_RULE
    assert pending_ack(rules, _door("off"), notices) == "door"
    assert pending_ack(rules, _door("off"), acknowledge(notices, "door")) is None


def test_an_auto_rule_above_takes_no_ack() -> None:
    auto = NotificationRule("auto", Condition("on", "light.x"))
    inputs = Inputs(states={"light.x": EntityState("on", {}), "binary_sensor.door": EntityState("on", {})})
    notices = advance((auto, DOOR_RULE), {}, inputs)
    assert shown_rule((auto, DOOR_RULE), inputs, notices) == auto
    assert pending_ack((auto, DOOR_RULE), inputs, notices) is None


@pytest.mark.parametrize(("pending", "colour"), [(True, "#FF0000"), (False, "#000000")])
def test_render_lights_a_pending_rule_only(pending, colour) -> None:
    settings = DeviceSettings(general=General(notifications=(DOOR_RULE,)), home=HomeSettings())
    notices = {"door": Notice(pending, frozenset())}
    desired = render(
        settings, LAYOUT, TOPICS, datetime(2026, 12, 12, tzinfo=UTC), _door("off"), notices
    ).desired
    assert desired[TOPICS.led_rgb_set("5-1", "wall")] == colour


def test_notices_round_trip_through_dict() -> None:
    notice = Notice(True, frozenset({"update.a@1", "update.b@2"}), '{"kind": "update"}')
    assert Notice.from_dict(notice.to_dict()) == notice
    assert notice.to_dict() == {
        "pending": True,
        "seen": ["update.a@1", "update.b@2"],
        "trigger": '{"kind": "update"}',
    }
    assert Notice.from_dict({"pending": True, "seen": []}) == Notice(True)


def test_a_changed_trigger_starts_the_rule_fresh() -> None:
    """An acknowledgement belongs to the trigger it was given for, not to the rule's name."""
    notices = _run(DOOR_RULE, _door("on"), "ack")
    window = NotificationRule("door", Condition("on", "binary_sensor.window"), clear="press")
    inputs = Inputs(states={"binary_sensor.window": EntityState("on", {})})
    assert advance((window,), notices, inputs)["door"].pending is True


def test_an_unchanged_trigger_keeps_the_acknowledgement() -> None:
    notices = _run(DOOR_RULE, _door("on"), "ack")
    recoloured = NotificationRule("door", DOOR, color=0x00FF00, clear="press")
    assert advance((recoloured,), notices, _door("on"))["door"].pending is False


def test_a_changed_trigger_is_forgotten_while_its_input_is_unknown() -> None:
    notices = _run(DOOR_RULE, _door("on"), "ack")
    window = NotificationRule("door", Condition("on", "binary_sensor.window"), clear="press")
    notices = advance((window,), notices, Inputs())
    assert notices["door"] == Notice(trigger=notices["door"].trigger)
    inputs = Inputs(states={"binary_sensor.window": EntityState("on", {})})
    assert advance((window,), notices, inputs)["door"].pending is True


def test_a_stored_notice_without_its_trigger_adopts_the_current_one() -> None:
    """Notices stored before triggers were recorded keep their acknowledgement."""
    notices = advance((DOOR_RULE,), {"door": Notice(False, frozenset({"on"}))}, _door("on"))
    assert notices["door"].pending is False
    assert notices["door"].trigger is not None


def test_a_threshold_saved_as_an_int_or_a_float_is_the_same_trigger() -> None:
    """The panel's JSON turns 1000.0 into 1000."""
    co2 = Inputs(states={"sensor.co2": EntityState("1200", {})})
    as_float = NotificationRule("co2", Condition("above", "sensor.co2", value=1000.0), clear="press")
    as_int = NotificationRule("co2", Condition("above", "sensor.co2", value=1000), clear="press")
    notices = acknowledge(advance((as_float,), {}, co2), "co2")
    assert advance((as_int,), notices, co2)["co2"].pending is False
