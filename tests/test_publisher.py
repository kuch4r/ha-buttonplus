"""Rate-limited publisher: sends only changes, nothing while paused, bursts are spaced out."""

import asyncio

import pytest

from custom_components.buttonplus.runtime.publisher import DEFAULT_RATE, Publisher
from tests.common import Clock


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def sent() -> list[tuple[float, str, str, bool]]:
    return []


@pytest.fixture
def after_send() -> list:
    """Callbacks run once each, in order, after a send: lets a test act mid-burst."""
    return []


@pytest.fixture
def publisher(clock: Clock, sent: list, after_send: list) -> Publisher:
    async def send(topic: str, payload: str, retain: bool) -> None:
        sent.append((clock.now, topic, payload, retain))
        if after_send:
            after_send.pop(0)()

    return Publisher(send, sleep=clock.sleep)


def _topics(sent: list) -> list[tuple[str, str]]:
    return [(topic, payload) for _, topic, payload, _ in sent]


async def test_publishes_desired_output_once_resumed(publisher: Publisher, sent: list) -> None:
    publisher.update({"t/a": "1", "t/b": "2"})
    publisher.resume()
    await publisher.async_wait_idle()
    assert _topics(sent) == [("t/a", "1"), ("t/b", "2")]
    assert all(retain for *_, retain in sent)


async def test_volatile_topics_are_sent_non_retained(publisher: Publisher, sent: list) -> None:
    publisher.update({"t/a": "1", "t/b": "2"}, volatile={"t/b"})
    publisher.resume()
    await publisher.async_wait_idle()
    assert [(topic, payload, retain) for _, topic, payload, retain in sent] == [
        ("t/a", "1", True),
        ("t/b", "", True),
        ("t/b", "2", False),
    ]


async def test_only_changes_are_published(publisher: Publisher, sent: list) -> None:
    publisher.resume()
    publisher.update({"t/a": "1", "t/b": "2"})
    await publisher.async_wait_idle()
    sent.clear()
    publisher.update({"t/a": "1", "t/b": "3"})
    await publisher.async_wait_idle()
    assert _topics(sent) == [("t/b", "3")]


async def test_nothing_is_sent_while_paused(publisher: Publisher, sent: list) -> None:
    publisher.update({"t/a": "1"})
    await publisher.async_wait_idle()
    await asyncio.sleep(0)
    assert sent == []


async def test_pausing_mid_burst_stops_and_resuming_sends_the_rest(
    publisher: Publisher, sent: list, after_send: list
) -> None:
    after_send.append(publisher.pause)
    publisher.update({f"t/{i}": str(i) for i in range(5)})
    publisher.resume()
    await publisher.async_wait_idle()
    assert len(sent) == 1
    publisher.resume()
    await publisher.async_wait_idle()
    assert sorted(_topics(sent)) == [(f"t/{i}", str(i)) for i in range(5)]


async def test_a_burst_is_throttled(publisher: Publisher, sent: list) -> None:
    publisher.update({f"t/{i:02}": str(i) for i in range(20)})
    publisher.resume()
    await publisher.async_wait_idle()
    times = [at for at, *_ in sent]
    assert len(times) == 20
    gaps = [b - a for a, b in zip(times, times[1:], strict=False)]
    assert min(gaps) == pytest.approx(1 / DEFAULT_RATE)


async def test_latest_payload_wins_when_updated_during_a_burst(
    publisher: Publisher, sent: list, after_send: list
) -> None:
    after_send.append(lambda: publisher.update({"t/a": "1", "t/b": "2"}))
    publisher.update({"t/a": "1", "t/b": "1"})
    publisher.resume()
    await publisher.async_wait_idle()
    assert _topics(sent) == [("t/a", "1"), ("t/b", "2")]


async def test_resync_publishes_everything_again(publisher: Publisher, sent: list) -> None:
    publisher.update({"t/a": "1"})
    publisher.resume()
    await publisher.async_wait_idle()
    publisher.resync()
    await publisher.async_wait_idle()
    assert _topics(sent) == [("t/a", "1"), ("t/a", "1")]


async def test_a_failed_send_is_retried_on_the_next_update(clock: Clock, sent: list) -> None:
    failures = [True]

    async def send(topic: str, payload: str, retain: bool) -> None:
        if failures and failures.pop():
            raise ConnectionError("broker gone")
        sent.append((clock.now, topic, payload, retain))

    publisher = Publisher(send, sleep=clock.sleep)
    publisher.update({"t/a": "1"})
    publisher.resume()
    await publisher.async_wait_idle()
    assert sent == []
    publisher.update({"t/a": "1"})
    await publisher.async_wait_idle()
    assert _topics(sent) == [("t/a", "1")]


async def test_resync_during_a_send_sends_that_topic_again(
    publisher: Publisher, sent: list, after_send: list
) -> None:
    after_send.append(publisher.resync)
    publisher.update({"t/a": "1"})
    publisher.resume()
    await publisher.async_wait_idle()
    assert _topics(sent) == [("t/a", "1"), ("t/a", "1")]


async def test_stop_ends_a_burst_in_progress(publisher: Publisher, sent: list, after_send: list) -> None:
    publisher.update({"t/a": "1", "t/b": "2", "t/c": "3"})
    publisher.resume()
    after_send.append(publisher.stop)
    await publisher.async_wait_idle()
    assert _topics(sent) == [("t/a", "1")]
    assert publisher.paused


async def test_topics_no_longer_desired_are_cleared_once(publisher: Publisher, sent: list) -> None:
    publisher.resume()
    publisher.update({"t/a": "1", "t/b": "2"})
    await publisher.async_wait_idle()
    sent.clear()
    publisher.update({"t/a": "1"})
    await publisher.async_wait_idle()
    publisher.update({"t/a": "1"})
    await publisher.async_wait_idle()
    assert sent[0][1:] == ("t/b", "", True)
    assert len(sent) == 1


async def test_resync_clears_topics_removed_while_paused(publisher: Publisher, sent: list) -> None:
    """An apply removes a slot while publishing is paused; its retained value goes on resync."""
    publisher.resume()
    publisher.update({"t/a": "1", "t/b": "2"})
    await publisher.async_wait_idle()
    publisher.pause()
    publisher.update({"t/a": "1"})
    sent.clear()
    publisher.resume()
    publisher.resync()
    await publisher.async_wait_idle()
    assert _topics(sent) == [("t/a", "1"), ("t/b", "")]
