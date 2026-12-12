"""Which page the device shows. No Home Assistant imports.

The device's `page/state` is the truth (probe: it echoes every `page/set`). A press on a
page-specific button (`<position>-<page>`, page > 0) proves that page is showing, which
corrects a missed state message. Page 0 buttons are on every page and prove nothing.
"""

from __future__ import annotations

from ..core.navigation import NAV_PAGE


class PageTracker:
    def __init__(self) -> None:
        self.page: int | None = None  # unknown until the device reports it

    def state(self, payload: str) -> None:
        if payload.isdigit():
            self.page = int(payload)

    def press(self, button: str) -> None:
        _, _, page = button.rpartition("-")
        if page.isdigit() and int(page) != NAV_PAGE:
            self.page = int(page)
