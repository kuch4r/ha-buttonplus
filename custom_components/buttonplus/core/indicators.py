"""Indicator conditions: whether each indicator is on, from resolved inputs. No HA imports."""

from __future__ import annotations

from typing import Any

from .inputs import Inputs
from .requirements import Requirements
from .settings import Condition, Indicator

ON_STATES = frozenset({"on", "open", "home", "playing", "unlocked", "true"})
_TRUE_TEXT = frozenset({"1", "true", "yes", "on", "enable"})  # as HA's template conditions read text
_NO_STATE = ("unavailable", "unknown")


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


def requirements(indicators: tuple[Indicator, ...]) -> Requirements:
    conditions = [i.condition for i in indicators]
    return Requirements(
        entities=frozenset(c.entity for c in conditions if c.entity),
        templates=frozenset(c.template.strip() for c in conditions if c.kind == "template"),
    )


def _value(condition: Condition, inputs: Inputs) -> Any:
    state = inputs.state(condition.entity)
    if state is None:
        return None
    if condition.attribute:
        return state.attributes.get(condition.attribute)
    return None if state.state in _NO_STATE else state.state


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
