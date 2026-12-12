"""Desired output is a topic -> payload map; only what changed since the last send is published."""

from custom_components.buttonplus.core.output import CLEAR, Publish, diff


def test_everything_is_published_when_nothing_was_sent() -> None:
    assert diff({"t/b": "2", "t/a": "1"}, {}) == [Publish("t/a", "1"), Publish("t/b", "2")]


def test_only_changed_and_new_topics_are_published() -> None:
    sent = {"t/a": "1", "t/b": "2"}
    assert diff({"t/a": "1", "t/b": "3", "t/c": "4"}, sent) == [Publish("t/b", "3"), Publish("t/c", "4")]


def test_nothing_is_published_when_unchanged() -> None:
    assert diff({"t/a": "1"}, {"t/a": "1"}) == []


def test_topics_no_longer_desired_are_cleared() -> None:
    assert diff({"t/b": "2"}, {"t/a": "1", "t/b": "2"}) == [Publish("t/a", CLEAR)]


def test_clear_is_an_empty_retained_payload() -> None:
    assert CLEAR == ""
    assert diff({}, {"t/a": "1"})[0].retain is True


def test_cleared_topics_are_not_cleared_again() -> None:
    assert diff({}, {"t/a": CLEAR}) == []


def test_topics_in_unknown_state_are_published_or_cleared() -> None:
    """After a resync, what was sent is known but not whether the device still has it."""
    assert diff({"t/a": "1"}, {"t/a": None, "t/b": None}) == [Publish("t/a", "1"), Publish("t/b", CLEAR)]


def test_publishes_are_retained() -> None:
    assert Publish("t/a", "1").retain is True


def test_volatile_topic_first_clears_a_retained_value_then_is_not_retained() -> None:
    """A value retained before (e.g. by an older version) must not be replayed after a reboot."""
    assert diff({"t/a": "1", "t/b": "2"}, {}, volatile={"t/b"}) == [
        Publish("t/a", "1"),
        Publish("t/b", CLEAR),
    ]
    assert diff({"t/b": "2"}, {"t/b": CLEAR}, volatile={"t/b"}) == [Publish("t/b", "2", retain=False)]
    assert diff({"t/b": "2"}, {"t/b": None}, volatile={"t/b"}) == [Publish("t/b", CLEAR)]
