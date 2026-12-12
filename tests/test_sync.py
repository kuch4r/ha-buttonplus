"""Device sync: a device that comes back (first message after silence) gets one full throttled publish."""

import pytest

from custom_components.buttonplus.core.apply_state import Event, Machine, State
from custom_components.buttonplus.runtime.device_state import DeviceState
from custom_components.buttonplus.runtime.publisher import DEFAULT_RATE, Publisher
from custom_components.buttonplus.runtime.sync import SILENCE, DeviceSync
from tests.common import Clock
from tests.fake_device import FakeMqttDevice


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def device() -> FakeMqttDevice:
    return FakeMqttDevice()


@pytest.fixture
def desired(device: FakeMqttDevice) -> dict[str, str]:
    return {device.topics.item_value_set(str(i)): f"value {i}" for i in range(5)}


@pytest.fixture
def state() -> DeviceState:
    return DeviceState()


@pytest.fixture
def sync(clock: Clock, device: FakeMqttDevice, desired: dict, state: DeviceState) -> DeviceSync:
    publisher = Publisher(device.receive, sleep=clock.sleep)
    publisher.update(desired)
    return DeviceSync(state, publisher, clock=clock)


async def _deliver(sync: DeviceSync, messages: list) -> None:
    for _topic, _payload in messages:
        sync.device_message()
    await sync.async_wait_idle()


async def _go_live(sync: DeviceSync, device: FakeMqttDevice) -> None:
    await _deliver(sync, device.periodic())
    device.received.clear()


async def test_first_message_from_offline_device_publishes_everything(sync, device, desired, state) -> None:
    await _deliver(sync, device.periodic())
    assert device.shown == desired
    assert all(retain for *_, retain in device.received)
    assert state.machine == Machine(State.LIVE)


async def test_regular_messages_publish_nothing(sync, device, clock) -> None:
    await _go_live(sync, device)
    for _ in range(5):
        clock.now += 10
        await _deliver(sync, device.periodic())
    assert device.received == []


async def test_reboot_triggers_one_full_throttled_publish(sync, device, desired, state, clock) -> None:
    await _go_live(sync, device)
    clock.now += SILENCE + 1
    start = clock.now
    await _deliver(sync, device.reboot())
    assert device.shown == desired
    assert len(device.received) == len(desired)
    assert clock.now - start == pytest.approx(len(desired) / DEFAULT_RATE)
    assert state.machine == Machine(State.LIVE)


async def test_nothing_is_published_while_applying(sync, device, state, clock) -> None:
    await _go_live(sync, device)
    state.fire(Event.APPLY)
    clock.now += SILENCE + 1
    await _deliver(sync, device.reboot())
    assert device.received == []
    assert state.machine == Machine(State.APPLYING)


async def test_verified_apply_resyncs(sync, device, desired, state) -> None:
    await _go_live(sync, device)
    for event in (Event.APPLY, Event.PUSHED):
        state.fire(event)
    device.reboot()
    state.fire(Event.VERIFIED)
    await sync.async_wait_idle()
    assert device.shown == desired
    assert state.machine == Machine(State.LIVE)


async def test_lost_device_is_resynced_when_it_comes_back(sync, device, desired, state) -> None:
    await _go_live(sync, device)
    sync.device_lost()
    assert state.machine == Machine(State.OFFLINE)
    await _deliver(sync, device.reboot())
    assert device.shown == desired
    assert state.machine == Machine(State.LIVE)


async def test_broker_reconnect_resyncs(sync, device, desired, state) -> None:
    await _go_live(sync, device)
    device.shown.clear()
    sync.broker_reconnected()
    await sync.async_wait_idle()
    assert device.shown == desired
    assert state.machine == Machine(State.LIVE)


async def test_reboot_during_the_initial_sync_restarts_it(sync, device, desired, state, clock) -> None:
    sync.device_message()
    clock.now += SILENCE + 1
    await _deliver(sync, device.reboot())
    assert device.shown == desired
    assert state.machine == Machine(State.LIVE)


async def test_stop_ends_the_sync_and_its_publishing(sync, device, state) -> None:
    sync.device_message()
    sync.stop()
    await sync.async_wait_idle()
    assert device.received == []
    assert state.machine.state is State.SYNCING


async def test_every_full_publish_reports_a_resync(clock, device, desired, state) -> None:
    """Also a reboot during a sync that is already running; the device lost the page too."""
    resyncs: list[None] = []
    publisher = Publisher(device.receive, sleep=clock.sleep)
    publisher.update(desired)
    sync = DeviceSync(state, publisher, clock=clock, on_resync=lambda: resyncs.append(None))
    sync.device_message()
    clock.now += SILENCE + 1
    await _deliver(sync, device.reboot())
    assert len(resyncs) == 2
