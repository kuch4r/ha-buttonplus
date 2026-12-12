"""Desired output is a topic -> payload map; only what changed since the last send is published."""

from custom_components.buttonplus.core.output import Publish, diff


def test_everything_is_published_when_nothing_was_sent() -> None:
    assert diff({"t/b": "2", "t/a": "1"}, {}) == [Publish("t/a", "1"), Publish("t/b", "2")]


def test_only_changed_and_new_topics_are_published() -> None:
    sent = {"t/a": "1", "t/b": "2"}
    assert diff({"t/a": "1", "t/b": "3", "t/c": "4"}, sent) == [Publish("t/b", "3"), Publish("t/c", "4")]


def test_nothing_is_published_when_unchanged() -> None:
    assert diff({"t/a": "1"}, {"t/a": "1"}) == []


def test_topics_no_longer_desired_are_not_published() -> None:
    assert diff({}, {"t/a": "1"}) == []


def test_publishes_are_retained() -> None:
    assert Publish("t/a", "1").retain is True


def test_volatile_topics_are_not_retained() -> None:
    assert diff({"t/a": "1", "t/b": "2"}, {}, volatile={"t/b"}) == [
        Publish("t/a", "1"),
        Publish("t/b", "2", retain=False),
    ]
