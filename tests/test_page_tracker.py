"""Current page: from the device's state topic, corrected by page-specific presses."""

from custom_components.buttonplus.runtime.page_tracker import PageTracker


def test_page_is_unknown_until_reported() -> None:
    assert PageTracker().page is None


def test_page_follows_the_state_topic() -> None:
    tracker = PageTracker()
    tracker.state("2")
    assert tracker.page == 2


def test_malformed_state_is_ignored() -> None:
    tracker = PageTracker()
    tracker.state("2")
    tracker.state("")
    tracker.state("x")
    assert tracker.page == 2


def test_press_on_a_page_specific_button_corrects_the_page() -> None:
    tracker = PageTracker()
    tracker.state("1")
    tracker.press("6-2")
    assert tracker.page == 2


def test_press_on_a_page_zero_button_proves_nothing() -> None:
    tracker = PageTracker()
    tracker.state("2")
    tracker.press("3-0")
    assert tracker.page == 2


def test_malformed_button_id_is_ignored() -> None:
    tracker = PageTracker()
    tracker.state("2")
    tracker.press("x")
    assert tracker.page == 2


def test_listeners_hear_page_changes_only() -> None:
    tracker = PageTracker()
    heard: list[int | None] = []
    unsubscribe = tracker.add_listener(lambda: heard.append(tracker.page))
    tracker.state("1")
    tracker.state("1")
    tracker.press("6-2")
    unsubscribe()
    tracker.state("1")
    assert heard == [1, 2]
