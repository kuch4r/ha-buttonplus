"""What HA shows on the device right now: settings + layout + `now` -> desired topics.

Pure; time and the HA states (`Inputs`) are inputs. `next_wakeup` is when the output
changes by time alone (the clock), so the runtime schedules exactly one timer.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from . import forecast, notifications
from .clock import clock_format, template_source
from .compiler import buttons, pages, shown_indicators, slot_map
from .compositor import compose, led_payloads, led_slots
from .features.lights import LIGHTS
from .features.thermostat import THERMOSTAT
from .features.weather import WEATHER
from .glyphs import charset, drawable
from .indicators import has_label, label_text, led_layers
from .inputs import Inputs
from .layout import Layout
from .navigation import HOME_PAGE, nav_positions
from .notifications import Notice
from .settings import DeviceSettings, LightsSettings, ThermostatSettings, WeatherSettings, Widget
from .textfit import aligned
from .topics import Topics, button_id

PLACEHOLDER = "--"
WEATHER_CONDITIONS = {
    "clear-night": "Clear",
    "cloudy": "Cloudy",
    "exceptional": "Exceptional",
    "fog": "Fog",
    "hail": "Hail",
    "lightning": "Lightning",
    "lightning-rainy": "Storm",
    "partlycloudy": "Partly cloudy",
    "pouring": "Pouring",
    "rainy": "Rainy",
    "snowy": "Snowy",
    "snowy-rainy": "Sleet",
    "sunny": "Sunny",
    "windy": "Windy",
    "windy-variant": "Windy",
}
_NO_STATE = ("unavailable", "unknown")


@dataclass(frozen=True)
class Render:
    desired: dict[str, str]
    next_wakeup: datetime | None
    volatile: frozenset[str] = frozenset()  # sent non-retained: stale after a reboot without HA


def render(
    settings: DeviceSettings,
    layout: Layout,
    topics: Topics,
    now: datetime,
    inputs: Inputs | None = None,
    notices: Mapping[str, Notice] | None = None,
    local: Mapping[str, Mapping[str, Any]] | None = None,
) -> Render:
    """`notices`: the "press" rules' states, as `notifications.advance` left them."""
    inputs = inputs or Inputs()
    slots = slot_map(settings, layout)
    desired: dict[str, str] = {}
    volatile: set[str] = set()
    next_wakeup: datetime | None = None
    for widget in settings.home.widgets:
        item = slots.get(f"home/{widget.id}")
        if item is None:
            continue
        topic = topics.item_value_set(item)
        if widget.source == "clock":
            text = now.strftime(clock_format(widget))
            volatile.add(topic)
            next_wakeup = min(filter(None, (next_wakeup, _next_minute(now))))
        elif widget.source == "entity":
            text = entity_value(widget, inputs)
        elif widget.source == "weather" and widget.options.get("show") == "forecast":
            entity = widget.options.get("entity", "")
            text = forecast.summary(inputs.forecast(entity), now)
            change = forecast.next_change(inputs.forecast(entity), now)
            next_wakeup = min(filter(None, (next_wakeup, change)), default=None)
        elif widget.source == "weather":
            text = weather_value(widget, inputs)
        elif widget.source == "notification":
            rule = notifications.shown_rule(settings.general.notifications, inputs, notices or {})
            text = rule.text if rule else ""
        else:
            result = inputs.template(template_source(widget))
            text = PLACEHOLDER if result is None else result
        glyphs = charset(widget.fontsize)
        desired[topic] = aligned(
            drawable(text, glyphs)[0],
            widget.options.get("label", ""),
            drawable(widget.options.get("unit", ""), glyphs)[0],
            width=widget.width,
            fontsize=widget.fontsize,
            align=widget.align,
        )
    for page in pages(settings):
        if isinstance(page.config, ThermostatSettings):
            page_local = local.get(page.ref) if local else None
            slot_values = THERMOSTAT.render_slots(page.config, inputs, page_local)
        elif isinstance(page.config, WeatherSettings):
            slot_values = WEATHER.render_slots(page.config, inputs, now)
            next_wakeup = min(filter(None, (next_wakeup, _next_midnight(now))))
        elif isinstance(page.config, LightsSettings):
            page_local = local.get(page.ref) if local else None
            slot_values = LIGHTS.render_slots(page.config, inputs, page_local)
        else:
            continue
        for item_plan in page.feature.plan(page.config, layout).items:
            item = slots.get(f"{page.ref}/{item_plan.slot}")
            if item is None:
                continue
            glyphs = charset(item_plan.fontsize)
            text = slot_values.get(item_plan.slot, PLACEHOLDER)
            desired[topics.item_value_set(item)] = aligned(
                drawable(text, glyphs)[0],
                item_plan.label,
                drawable(item_plan.unit, glyphs)[0],
                width=item_plan.width,
                fontsize=item_plan.fontsize,
                align=item_plan.align,
            )
    desired |= _button_output(settings, layout, topics, inputs, notices or {}, local)
    return Render(desired, next_wakeup, frozenset(volatile))


def _button_output(
    settings: DeviceSettings,
    layout: Layout,
    topics: Topics,
    inputs: Inputs,
    notices: Mapping[str, Notice],
    local: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, str]:
    """LEDs and indicator labels. Labels are always sent, so a cleared retained label never
    blanks the one compiled into the device config. Every LED of every compiled button is
    driven, unlit ones off, so no LED keeps a colour from an old retained message."""
    shown = shown_indicators(settings, layout)
    rules = settings.general.notifications
    slots = led_slots(buttons(settings, layout))
    feature_layers = []
    for page in pages(settings):
        if isinstance(page.config, ThermostatSettings):
            feature_layers += THERMOSTAT.led_layers(page.config, page.number, inputs, layout)
        elif isinstance(page.config, LightsSettings):
            page_local = local.get(page.ref) if local else None
            feature_layers += LIGHTS.led_layers(page.config, page.number, inputs, page_local)
    layers = (
        feature_layers
        + led_layers(shown, inputs)
        + notifications.led_layers(notifications.shown_rule(rules, inputs, notices), layout)
    )
    output = led_payloads(compose(layers, slots), topics)
    output |= {
        topics.button_label_set(button_id(i.button, HOME_PAGE)): label_text(i, inputs)
        for i in shown
        if has_label(i)
    }
    used_by_nav = nav_positions(layout, settings.general.navigation) or ()
    for page in pages(settings):
        if isinstance(page.config, LightsSettings):
            page_local = local.get(page.ref) if local else None
            for btn in page.config.buttons:
                if btn.button in layout.buttons and btn.button not in used_by_nav:
                    lbl = LIGHTS.button_label(btn, inputs, page_local)
                    if lbl:
                        output[topics.button_label_set(button_id(btn.button, page.number))] = lbl
    return output


def _next_minute(now: datetime) -> datetime:
    """In UTC, so a local hour repeated at a DST change is neither skipped nor in the past."""
    utc = now.astimezone(UTC).replace(second=0, microsecond=0)
    return utc + timedelta(minutes=1)


def _next_midnight(now: datetime) -> datetime:
    """Next local midnight in UTC, so Weather Today/Tomorrow columns roll over at day change."""
    next_day = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return next_day.astimezone(UTC)


def entity_value(widget: Widget, inputs: Inputs) -> str:
    """The entity's state, or one of its attributes, rounded; unit and label are static."""
    state = inputs.state(widget.options.get("entity", ""))
    if state is None:
        return PLACEHOLDER
    attribute = widget.options.get("attribute")
    if attribute:
        value = state.attributes.get(attribute)
    else:
        value = None if state.state in _NO_STATE else state.state
    if value is None:
        return PLACEHOLDER
    return _rounded(value, widget.options.get("round"))


def weather_value(widget: Widget, inputs: Inputs) -> str:
    """The condition in words; an unknown condition is shown as HA reports it."""
    state = inputs.state(widget.options.get("entity", ""))
    if state is None or state.state in _NO_STATE:
        return PLACEHOLDER
    return WEATHER_CONDITIONS.get(state.state, state.state)


def _rounded(value: Any, places: int | None) -> str:
    """Half up, so the preview shows what the device shows; text and non-finite numbers pass through."""
    if places is None or isinstance(value, bool):
        return str(value)
    try:
        number = Decimal(str(value))
        if not number.is_finite():
            return str(value)
        return str(number.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP))
    except ArithmeticError:  # also too many places for the context precision
        return str(value)
