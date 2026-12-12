"""Notification rules: which one is shown, and the LEDs it lights. No HA imports.

Rules are listed highest priority first. Only the first active rule is shown, on every page
including the navigation buttons; it clears by itself once its trigger ends.
"""

from __future__ import annotations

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
