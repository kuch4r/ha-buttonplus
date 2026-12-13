"""Notification rules: which one is shown, and the LEDs it lights. No HA imports.

Rules are listed highest priority first. Only the first shown rule lights, on every page
including the navigation buttons. An "auto" rule is shown while its trigger holds. A "press"
rule latches: a new trigger instance makes it pending, and it stays shown, even after the
trigger ends, until a press acknowledges it. It is then hidden until the trigger fires anew.
Editing a rule's trigger starts it fresh, as if the rule were new.

Trigger instances: a condition fires anew when it turns true again; "update" when an update
entity offers a version not seen before; "notification" when a new persistent notification
appears. An update installed or a notification dismissed does not re-trigger.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from . import indicators
from .compositor import LedLayer, Priority
from .inputs import Inputs
from .layout import Layout
from .requirements import Requirements
from .settings import NotificationRule


def is_active(rule: NotificationRule, inputs: Inputs) -> bool:
    kind = rule.trigger.kind
    if kind == "update":
        return any(state.state == "on" for state in inputs.domain("update").values())
    if kind == "notification":
        return bool(inputs.notifications)
    return indicators.is_on(rule.trigger, inputs)


def active_rule(rules: tuple[NotificationRule, ...], inputs: Inputs) -> NotificationRule | None:
    return next((rule for rule in rules if is_active(rule, inputs)), None)


@dataclass(frozen=True)
class Notice:
    """A "press" rule's state, persisted so an acknowledgement survives a restart."""

    pending: bool = False
    seen: frozenset[str] = frozenset()  # the trigger instances present at the last look
    trigger: str | None = None  # the trigger this state is for; None in notices stored before

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Notice:
        trigger = data.get("trigger")
        return cls(
            bool(data.get("pending")),
            frozenset(str(i) for i in data.get("seen", [])),
            trigger if isinstance(trigger, str) else None,
        )

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"pending": self.pending, "seen": sorted(self.seen)}
        if self.trigger is not None:
            data["trigger"] = self.trigger
        return data


def trigger_key(rule: NotificationRule) -> str:
    data = rule.trigger.to_dict()
    if rule.trigger.kind in ("above", "below"):
        data["value"] = float(data["value"])  # 1000 and 1000.0 are the same threshold
    return json.dumps(data, sort_keys=True)


def instances(rule: NotificationRule, inputs: Inputs) -> frozenset[str] | None:
    """The trigger instances present now; None while the trigger's input is not known yet."""
    trigger = rule.trigger
    if trigger.kind == "update":
        return frozenset(
            f"{entity_id}@{state.attributes.get('latest_version', '')}"
            for entity_id, state in inputs.domain("update").items()
            if state.state == "on"
        )
    if trigger.kind == "notification":
        return frozenset(inputs.notifications)
    if trigger.kind == "template":
        if inputs.template(trigger.template.strip()) is None:
            return None
    else:
        state = inputs.state(trigger.entity)
        if state is None or state.state in indicators.NO_STATE:  # attributes are gone too
            return None
    return frozenset({"on"}) if indicators.is_on(trigger, inputs) else frozenset()


def advance(
    rules: tuple[NotificationRule, ...], notices: Mapping[str, Notice], inputs: Inputs
) -> dict[str, Notice]:
    """Every "press" rule's next state; rules that are gone are forgotten."""
    advanced = {}
    for rule in rules:
        if rule.clear != "press":
            continue
        key = trigger_key(rule)
        notice = notices.get(rule.id, Notice())
        if notice.trigger not in (None, key):
            notice = Notice()
        present = instances(rule, inputs)
        if present is not None:
            seen = present | _still_offered(rule, notice.seen, present)
            notice = Notice(notice.pending or bool(present - notice.seen), seen)
        advanced[rule.id] = replace(notice, trigger=key)
    return advanced


def _still_offered(rule: NotificationRule, seen: frozenset[str], present: frozenset[str]) -> frozenset[str]:
    """An update's version stays seen until the entity offers another one: an update entity
    that is off or unavailable while its version list loads must not re-trigger the rule."""
    if rule.trigger.kind != "update":
        return frozenset()
    offering = {instance.split("@", 1)[0] for instance in present}
    return frozenset(i for i in seen if i.split("@", 1)[0] not in offering)


def acknowledge(notices: Mapping[str, Notice], rule_id: str) -> dict[str, Notice]:
    updated = dict(notices)
    if rule_id in updated:
        updated[rule_id] = replace(updated[rule_id], pending=False)
    return updated


def shown_rule(
    rules: tuple[NotificationRule, ...], inputs: Inputs, notices: Mapping[str, Notice]
) -> NotificationRule | None:
    return next(
        (
            rule
            for rule in rules
            if (notices.get(rule.id, Notice()).pending if rule.clear == "press" else is_active(rule, inputs))
        ),
        None,
    )


def pending_ack(
    rules: tuple[NotificationRule, ...], inputs: Inputs, notices: Mapping[str, Notice]
) -> str | None:
    """The shown rule if a press clears it: the next press acknowledges it instead of acting."""
    rule = shown_rule(rules, inputs, notices)
    return rule.id if rule is not None and rule.clear == "press" else None


def led_layers(rule: NotificationRule | None, layout: Layout) -> list[LedLayer]:
    if rule is None:
        return []
    positions = rule.buttons or layout.buttons
    return [
        LedLayer(position, side, rule.color, Priority.NOTIFICATION, page=None)
        for position in positions
        if position in layout.buttons
        for side in rule.sides
    ]


def requirements(rules: tuple[NotificationRule, ...]) -> Requirements:
    triggers = [rule.trigger for rule in rules]
    return Requirements(
        entities=frozenset(t.entity for t in triggers if t.entity),
        domains=frozenset({"update"} if any(t.kind == "update" for t in triggers) else ()),
        templates=frozenset(
            source for t in triggers if t.kind == "template" and (source := t.template.strip())
        ),
        notifications=any(t.kind == "notification" for t in triggers),
    )


def rule_ref(rule: NotificationRule) -> str:
    return f"general/notification/{rule.id}"
