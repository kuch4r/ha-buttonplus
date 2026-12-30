"""Indicator conditions: whether each indicator is on, from resolved inputs. No HA imports."""

from __future__ import annotations

from typing import Any

from .compositor import LedLayer, Priority
from .glyphs import drawable
from .inputs import Inputs
from .navigation import HOME_PAGE
from .requirements import Requirements
from .settings import Condition, Indicator

ON_STATES = frozenset({"on", "open", "home", "playing", "unlocked", "true"})
_TRUE_TEXT = frozenset({"1", "true", "yes", "on", "enable"})  # as HA's template conditions read text
NO_STATE = ("unavailable", "unknown")


def is_on(condition: Condition, inputs: Inputs) -> bool:
    """False when the entity, attribute or template result is missing or unavailable."""
    if condition.kind == "template":
        result = inputs.template(condition.template.strip())
        return result is not None and _truthy(result)

    value = _value(condition, inputs)
    if value is None:
        return False
    if condition.kind == "on":
        return value is True or str(value).lower() in ON_STATES
    if condition.kind == "equals":
        return str(value) == condition.value
    number = _number(value)
    if number is None:
        return False
    assert isinstance(condition.value, int | float)
    return number > condition.value if condition.kind == "above" else number < condition.value


def led_layers(indicators: list[Indicator], inputs: Inputs) -> list[LedLayer]:
    """Home-page layers: `color` while on, `off_color` while off; no layer leaves the LED dark."""
    layers = []
    for indicator in indicators:
        if indicator.condition is None:
            continue
        color = indicator.color if is_on(indicator.condition, inputs) else indicator.off_color
        if color is not None:
            layers += [
                LedLayer(indicator.button, side, color, Priority.INDICATOR, HOME_PAGE)
                for side in indicator.sides
            ]
    return layers


def has_label(indicator: Indicator) -> bool:
    return bool(indicator.label or indicator.label_entity)


def label_text(indicator: Indicator, inputs: Inputs) -> str:
    """As the button display draws it (the small font); an entity with no value shows `--`."""
    if not indicator.label_entity:
        return drawable(indicator.label)[0]
    state = inputs.state(indicator.label_entity)
    if state is None:
        value = None
    elif indicator.label_attribute:
        value = state.attributes.get(indicator.label_attribute)
    else:
        value = None if state.state in NO_STATE else state.state
    return drawable("--" if value is None else str(value))[0]


def requirements(indicators: tuple[Indicator, ...]) -> Requirements:
    conditions = [i.condition for i in indicators if i.condition is not None]
    return Requirements(
        entities=frozenset(c.entity for c in conditions if c.entity)
        | frozenset(i.label_entity for i in indicators if i.label_entity),
        templates=frozenset(c.template.strip() for c in conditions if c.kind == "template"),
    )


def _value(condition: Condition, inputs: Inputs) -> Any:
    state = inputs.state(condition.entity)
    if state is None:
        return None
    if condition.attribute:
        return state.attributes.get(condition.attribute)
    return None if state.state in NO_STATE else state.state


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _truthy(text: str) -> bool:
    text = text.strip().lower()
    if text in _TRUE_TEXT:
        return True
    number = _number(text)
    return bool(number) and number == number  # NaN is not true
