"""Which page the device shows. No Home Assistant imports.

The device's `page/state` is the truth (probe: it echoes every `page/set`). A press on a
page-specific button (`<position>-<page>`, page > 0) proves that page is showing, which
corrects a missed state message. Page 0 buttons are on every page and prove nothing.
"""

from __future__ import annotations

from collections.abc import Callable

from ..core.navigation import NAV_PAGE


class PageTracker:
    def __init__(self) -> None:
        self._page: int | None = None  # unknown until the device reports it
        self._listeners: list[Callable[[], None]] = []

    @property
    def page(self) -> int | None:
        return self._page

    @page.setter
    def page(self, page: int | None) -> None:
        if page != self._page:
            self._page = page
            for listener in list(self._listeners):
                listener()

    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Called after every change of `page`; returns the unsubscribe function."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def state(self, payload: str) -> None:
        if payload.isdigit():
            self.page = int(payload)

    def press(self, button: str) -> None:
        _, _, page = button.rpartition("-")
        if page.isdigit() and int(page) != NAV_PAGE:
            self.page = int(page)
