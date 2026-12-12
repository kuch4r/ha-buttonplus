"""Features plan pages; the compiler turns every page's plan into display items and slots."""

from dataclasses import dataclass

from custom_components.buttonplus.core.compiler import (
    MAX_DISPLAY_ITEMS,
    Page,
    Problem,
    items_for,
    pages,
    problems_for,
    slots_for,
)
from custom_components.buttonplus.core.features.home import HOME
from custom_components.buttonplus.core.layout import Layout, parse_layout
from custom_components.buttonplus.core.navigation import HOME_PAGE
from custom_components.buttonplus.core.plan import ItemPlan, PagePlan
from custom_components.buttonplus.core.requirements import Requirements
from custom_components.buttonplus.core.settings import default_settings
from tests.common import load_device_config

LAYOUT = parse_layout(load_device_config("reference_3.1.9-V2")["info"])
NO_DISPLAY = parse_layout({"connectors": [{"id": 0, "connector": 1, "type": 1}]})


@dataclass(frozen=True)
class DummyConfig:
    labels: tuple[str, ...]


class Dummy:
    """One centred item per label, stacked from the top."""

    type = "dummy"

    def validate(self, config: DummyConfig, layout: Layout) -> list[Problem]:
        return [Problem("empty", "")] if not config.labels else []

    def requirements(self, config: DummyConfig) -> Requirements:
        return Requirements()

    def plan(self, config: DummyConfig, layout: Layout) -> PagePlan:
        return PagePlan(
            items=tuple(
                ItemPlan(
                    slot=f"line{i}",
                    x=20 * (i // 10),
                    y=10 * (i % 10),
                    width=20,
                    fontsize=1,
                    align="center",
                    label=label,
                )
                for i, label in enumerate(config.labels)
            )
        )


def _pages(*labels: str) -> list[Page]:
    return [*pages(default_settings()), Page(2, "dummy", Dummy(), DummyConfig(labels))]


def test_settings_have_home_on_page_one() -> None:
    (home,) = pages(default_settings())
    assert (home.number, home.ref, home.feature) == (HOME_PAGE, "home", HOME)


def test_a_feature_page_becomes_display_items_on_its_page() -> None:
    items = items_for(_pages("A", "B"), LAYOUT)
    assert [(i["displayitemid"], i["page"], i["label"], i["y"]) for i in items] == [
        ("0", HOME_PAGE, "", 0),
        ("1", 2, "A", 0),
        ("2", 2, "B", 10),
    ]
    assert items[1] == {
        "displayitemid": "1",
        "x": 0,
        "y": 0,
        "page": 2,
        "boxtype": 0,
        "fontsize": 1,
        "align": 1,
        "width": 20,
        "label": "A",
        "unit": "",
        "round": None,
        "topics": [],
    }


def test_slots_are_named_by_page_and_slot() -> None:
    slots = slots_for(_pages("A", "B"), LAYOUT)
    assert slots == {"home/clock": "0", "dummy/line0": "1", "dummy/line1": "2"}


def test_feature_problems_are_prefixed_with_the_page() -> None:
    assert problems_for(_pages(), LAYOUT) == [Problem("empty", "dummy")]
    assert problems_for(_pages("A"), LAYOUT) == []


def test_items_past_the_right_edge_are_reported_on_any_page() -> None:
    class Wide(Dummy):
        def plan(self, config, layout):
            return PagePlan(items=(ItemPlan(slot="w", x=60, y=0, width=50, fontsize=2, align="left"),))

    page = Page(2, "wide", Wide(), DummyConfig(("x",)))
    assert problems_for([page], LAYOUT) == [Problem("widget_overflow", "wide/w")]


def test_the_item_limit_counts_all_pages_and_names_the_page_that_crosses_it() -> None:
    labels = tuple(str(n) for n in range(MAX_DISPLAY_ITEMS))
    the_pages = _pages(*labels)
    assert problems_for(the_pages, LAYOUT) == [Problem("too_many_display_items", "dummy")]
    items = items_for(the_pages, LAYOUT)
    assert len(items) == MAX_DISPLAY_ITEMS
    assert len(slots_for(the_pages, LAYOUT)) == MAX_DISPLAY_ITEMS


def test_without_a_display_no_page_compiles_items() -> None:
    assert items_for(_pages("A"), NO_DISPLAY) == []
    assert problems_for(_pages("A"), NO_DISPLAY) == [
        Problem("no_display", "home"),
        Problem("no_display", "dummy"),
    ]
