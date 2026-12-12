"""Runtime state machine: offline -> syncing -> live -> applying -> verifying -> syncing -> live."""

import pytest

from custom_components.buttonplus.core.apply_state import Event, Machine, State, transition


def _run(*events: Event, start: Machine | None = None) -> Machine:
    machine = start or Machine()
    for event in events:
        machine = transition(machine, event)
    return machine


LIVE = _run(Event.DEVICE_SEEN, Event.SYNCED)


def test_starts_offline_and_goes_live() -> None:
    assert Machine().state is State.OFFLINE
    assert _run(Event.DEVICE_SEEN).state is State.SYNCING
    assert LIVE.state is State.LIVE


def test_successful_apply_resyncs_then_goes_live() -> None:
    states = []
    machine = LIVE
    for event in (Event.APPLY, Event.PUSHED, Event.VERIFIED, Event.SYNCED):
        machine = transition(machine, event)
        states.append(machine.state)
    assert states == [State.APPLYING, State.VERIFYING, State.SYNCING, State.LIVE]


@pytest.mark.parametrize("steps", [(Event.APPLY,), (Event.APPLY, Event.PUSHED)])
def test_failure_at_any_step_resyncs(steps: tuple[Event, ...]) -> None:
    assert _run(*steps, Event.FAILED, start=LIVE) == Machine(State.SYNCING)


def test_second_apply_while_applying_runs_after_the_first() -> None:
    machine = _run(Event.APPLY, Event.PUSHED, Event.APPLY, start=LIVE)
    assert machine == Machine(State.VERIFYING, queued=True)
    assert transition(machine, Event.VERIFIED) == Machine(State.APPLYING)


def test_second_apply_still_runs_when_the_first_fails() -> None:
    machine = _run(Event.APPLY, Event.APPLY, Event.FAILED, start=LIVE)
    assert machine == Machine(State.APPLYING)


def test_apply_runs_while_mqtt_is_silent() -> None:
    """Apply only needs HTTP; it is how broken broker settings on the device get fixed."""
    assert transition(Machine(), Event.APPLY) == Machine(State.APPLYING)


def test_device_rebooting_during_apply_is_not_offline() -> None:
    applying = _run(Event.APPLY, start=LIVE)
    assert transition(applying, Event.DEVICE_LOST) == applying
    verifying = transition(applying, Event.PUSHED)
    assert transition(verifying, Event.DEVICE_LOST) == verifying


@pytest.mark.parametrize("start", [LIVE, _run(Event.DEVICE_SEEN)])
def test_reboot_or_reconnect_resyncs(start: Machine) -> None:
    assert transition(start, Event.REBOOT).state is State.SYNCING


@pytest.mark.parametrize("start", [LIVE, _run(Event.DEVICE_SEEN)])
def test_lost_device_goes_offline(start: Machine) -> None:
    assert transition(start, Event.DEVICE_LOST).state is State.OFFLINE


def test_detached_ignores_everything_but_attach_and_apply() -> None:
    detached = _run(Event.APPLY, Event.DETACH, start=LIVE)
    assert detached == Machine(State.DETACHED)
    for event in (Event.DEVICE_LOST, Event.DEVICE_SEEN, Event.REBOOT, Event.SYNCED, Event.FAILED):
        assert transition(detached, event) == detached
    assert transition(detached, Event.ATTACH).state is State.SYNCING
    assert transition(detached, Event.APPLY).state is State.APPLYING


@pytest.mark.parametrize(
    ("state", "publishing"),
    [(s, s in (State.SYNCING, State.LIVE)) for s in State],
)
def test_publishing_only_while_syncing_or_live(state: State, publishing: bool) -> None:
    assert Machine(state).publishing is publishing


def test_unexpected_events_change_nothing() -> None:
    assert transition(LIVE, Event.VERIFIED) == LIVE
    assert transition(LIVE, Event.PUSHED) == LIVE
    assert transition(Machine(), Event.SYNCED) == Machine()
