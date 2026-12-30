"""Settings + layout + current device config -> the config to POST to /configsave. No HA imports.

The device config stays a raw dict: only owned sections and fields are replaced, so fields
this integration does not know (newer firmware, sensors, Wi-Fi) are posted back unchanged.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from . import notifications
from .broker import owned_brokers
from .features.base import Feature
from .features.home import HOME, indicator_ref
from .features.lights import LIGHTS
from .features.thermostat import BUTTON_LABELS as THERMOSTAT_BUTTON_LABELS
from .features.thermostat import THERMOSTAT
from .features.weather import WEATHER
from .glyphs import charset, drawable
from .layout import Layout
from .navigation import HOME_PAGE, NAV_PAGE, Nav, nav_buttons, nav_buttons_present, nav_positions
from .navigation import pages as page_order
from .plan import ItemPlan, Problem
from .requirements import Requirements
from .settings import DeviceSettings, Indicator, LightsSettings, Navigation, ThermostatSettings
from .topics import LED_SIDES, button_id

_FEATURES: dict[str, Feature] = {"thermostat": THERMOSTAT, "weather": WEATHER, "lights": LIGHTS}

__all__ = ["HOME_PAGE", "Problem"]

OWNED_SECTIONS = ("buttons", "displayitems")  # brokers: one owned entry, see owned_brokers
# 1.12.3 fixed reboots with more than about 20 display items; 3.x limits are not measured yet.
MAX_DISPLAY_ITEMS = 20
# `align` anchors the box on the screen, x/y offset it from there (firmware 3.1.9); text is always
# drawn from the box's left edge. Top left keeps x/y the box's corner; render pads the text.
TOP_LEFT = 0
_CHEVRON = {Nav.PREVIOUS: "19,4 11,12 19,20", Nav.NEXT: "11,4 19,12 11,20"}


@dataclass(frozen=True)
class Page:
    """A device page: its number, the name its slots and problems go by, and what draws it."""

    number: int
    ref: str
    feature: Feature
    config: Any


def pages(settings: DeviceSettings) -> list[Page]:
    return [Page(HOME_PAGE, "home", HOME, settings.home)] + [
        Page(HOME_PAGE + 1 + index, page.id, _FEATURES[page.type], page.config)
        for index, page in enumerate(settings.pages)
    ]


def requirements(settings: DeviceSettings) -> Requirements:
    """What every page needs from HA."""
    result = Requirements()
    for page in pages(settings):
        result |= page.feature.requirements(page.config)
    return result | notifications.requirements(settings.general.notifications)


def referenced_entities(settings: DeviceSettings) -> frozenset[str]:
    """Every entity the settings name: shown or tested, toggled or run, and the lux brightness sensor."""
    brightness = settings.general.brightness
    sensor = {brightness.sensor} if brightness.mode == "lux" and brightness.sensor else set()
    actions = {i.action.entity for i in settings.home.indicators if i.action.entity}
    return requirements(settings).entities | actions | sensor


def validate(settings: DeviceSettings, layout: Layout) -> list[Problem]:
    """Problems with `settings` on this layout. Items over the limit or without a display are not compiled."""
    problems = problems_for(pages(settings), layout)
    navigation = settings.general.navigation
    if navigation != Navigation() and not nav_buttons_present(layout, navigation):
        problems.append(Problem("nav_button_missing", "general/navigation"))
    used_by_nav = nav_positions(layout, navigation) or ()
    problems += [
        Problem("indicator_on_navigation", f"{HOME.type}/{indicator_ref(i)}")
        for i in settings.home.indicators
        if i.button in used_by_nav
    ]
    for page in pages(settings):
        if isinstance(page.config, ThermostatSettings):
            problems += [
                Problem("thermostat_button_on_navigation", f"{page.ref}/button/{role}")
                for role, pos in page.config.buttons.assigned()
                if pos in used_by_nav
            ]
        elif isinstance(page.config, LightsSettings):
            problems += [
                Problem("lights_button_on_navigation", f"{page.ref}/button/{btn.button}")
                for btn in page.config.buttons
                if btn.button in used_by_nav
            ]
    order = page_order(settings)
    problems += [
        Problem("indicator_page_missing", f"{HOME.type}/{indicator_ref(i)}")
        for i in settings.home.indicators
        if i.action.kind == "page" and i.action.page not in order
    ]
    problems += [
        Problem("notification_button_missing", notifications.rule_ref(rule))
        for rule in settings.general.notifications
        if any(b not in layout.buttons for b in rule.buttons)
    ]
    lines = [w for w in settings.home.widgets if w.source == "notification"]
    problems += [
        Problem("notification_text_undrawable", notifications.rule_ref(rule))
        for rule in settings.general.notifications
        if any(drawable(rule.text, charset(w.fontsize))[1] for w in lines)
    ]
    return problems


def problems_for(the_pages: list[Page], layout: Layout) -> list[Problem]:
    problems: list[Problem] = []
    count = 0
    for page in the_pages:
        plan = page.feature.plan(page.config, layout)
        if plan.items and not layout.has_display:
            problems.append(Problem("no_display", page.ref))
            continue
        problems += [
            Problem(p.code, f"{page.ref}/{p.ref}" if p.ref else page.ref)
            for p in page.feature.validate(page.config, layout)
        ]
        problems += [
            Problem("widget_overflow", f"{page.ref}/{item.slot}")
            for item in plan.items
            if item.x + item.width > 100 or item.y + item.height > 100
        ]
        problems += [
            Problem("widget_overlap", f"{page.ref}/{item.slot}")
            for index, item in enumerate(plan.items)
            if any(item.overlaps(earlier) for earlier in plan.items[:index])
        ]
        problems += [
            Problem("undrawable_text", f"{page.ref}/{item.slot}") for item in plan.items if _undrawable(item)
        ]
        if count <= MAX_DISPLAY_ITEMS < count + len(plan.items):
            problems.append(Problem("too_many_display_items", page.ref))
        count += len(plan.items)
    return problems


def _undrawable(item: ItemPlan) -> bool:
    """Assumed: labels use the small font, units the item's font size (°C/°F/AM/PM are in the large set)."""
    return bool(drawable(item.label)[1] or drawable(item.unit, charset(item.fontsize))[1])


def slot_map(settings: DeviceSettings, layout: Layout) -> dict[str, str]:
    """Slot name (`<page ref>/<slot>`, e.g. `home/<widget id>`) -> displayitemid, for publishing values."""
    return slots_for(pages(settings), layout)


def slots_for(the_pages: list[Page], layout: Layout) -> dict[str, str]:
    return {f"{page.ref}/{item.slot}": item_id for item_id, page, item in _planned_items(the_pages, layout)}


def compile_config(
    settings: DeviceSettings, layout: Layout, device_config: dict[str, Any], broker: dict[str, Any]
) -> dict[str, Any]:
    """The `configsave` body for `settings`; `device_config` (a GET /config response) is not modified.

    `broker` is the entry's broker (host, port, username, password) as the device must reach it.
    """
    compiled = {key: copy.deepcopy(value) for key, value in device_config.items() if key != "info"}
    compiled["buttons"] = buttons(settings, layout)
    compiled["displayitems"] = display_items(settings, layout)
    compiled["brokers"] = owned_brokers(compiled.get("brokers") or [], broker)
    return compiled


def buttons(settings: DeviceSettings, layout: Layout) -> list[dict[str, Any]]:
    """Nav buttons on page 0, then Home's indicator buttons; LEDs and dynamic labels are set over MQTT.

    With notification rules, every other button is compiled blank on every page, so a rule
    has an LED to light wherever the device is.
    """
    used_by_nav = nav_positions(layout, settings.general.navigation) or ()
    compiled = [
        _button(button, NAV_PAGE, svg=_chevron(nav))
        for button, nav in nav_buttons(layout, settings.general.navigation).items()
    ] + [
        _button(
            button_id(i.button, HOME_PAGE), HOME_PAGE, label="" if i.label_entity else drawable(i.label)[0]
        )
        for i in shown_indicators(settings, layout)
    ]
    for page in pages(settings):
        if isinstance(page.config, ThermostatSettings):
            assigned = {
                pos: THERMOSTAT_BUTTON_LABELS[role]
                for role, pos in page.config.buttons.assigned()
                if pos in layout.buttons and pos not in used_by_nav
            }
            compiled += [
                _button(button_id(pos, page.number), page.number, label=assigned.get(pos, ""))
                for pos in layout.buttons
                if pos not in used_by_nav
            ]
        elif isinstance(page.config, LightsSettings):
            compiled += [
                _button(
                    button_id(btn.button, page.number),
                    page.number,
                    label=drawable(btn.label)[0] if btn.label else "",
                )
                for btn in page.config.buttons
                if btn.button in layout.buttons and btn.button not in used_by_nav
            ]
    if settings.general.notifications:
        order = page_order(settings)
        taken = {
            (b["position"], page)
            for b in compiled
            for page in (order if b["page"] == NAV_PAGE else (b["page"],))
        }
        compiled += [
            _button(button_id(position, page), page)
            for page in order
            for position in layout.buttons
            if (position, page) not in taken
        ]
    return compiled


def shown_indicators(settings: DeviceSettings, layout: Layout) -> list[Indicator]:
    """Indicators whose button exists and does not page; the others are reported by `validate`."""
    used_by_nav = nav_positions(layout, settings.general.navigation) or ()
    return [i for i in settings.home.indicators if i.button in layout.buttons and i.button not in used_by_nav]


def _chevron(nav: Nav) -> str:
    return (
        '<svg width="60" height="60" viewBox="0 0 30 24">'
        f'<polyline points="{_CHEVRON[nav]}" fill="none" stroke="#fff" stroke-width="3"/></svg>'
    )


def _button(button: str, page: int, label: str = "", svg: str = "") -> dict[str, Any]:
    return {
        "buttonid": button,
        "position": int(button.split("-")[0]),
        "page": page,
        "label": label,
        "toplabel": "",
        "svg": svg,
        "longdelay": 40,
        "longrepeat": 15,
        "topics": [],
        "leds": [{"frontwall": side, "onrgb": 0, "topics": []} for side in LED_SIDES],
    }


def _planned_items(the_pages: list[Page], layout: Layout) -> list[tuple[str, Page, ItemPlan]]:
    """Every page's items in page order, numbered across pages, up to the device limit."""
    if not layout.has_display:
        return []
    planned = [(page, item) for page in the_pages for item in page.feature.plan(page.config, layout).items]
    return [(str(index), page, item) for index, (page, item) in enumerate(planned[:MAX_DISPLAY_ITEMS])]


def display_items(settings: DeviceSettings, layout: Layout) -> list[dict[str, Any]]:
    return items_for(pages(settings), layout)


def items_for(the_pages: list[Page], layout: Layout) -> list[dict[str, Any]]:
    return [
        {
            "displayitemid": item_id,
            "x": item.x,
            "y": item.y,
            "page": page.number,
            "boxtype": 0,
            "fontsize": item.fontsize,
            "align": TOP_LEFT,
            "width": item.width,
            "label": drawable(item.label)[0],
            "unit": drawable(item.unit, charset(item.fontsize))[0],
            "round": item.round,
            "topics": [],
        }
        for item_id, page, item in _planned_items(the_pages, layout)
    ]
