import json

from mngr_backlight.tracker import WaitingTracker


def agent(agent_id: str, name: str, state: str, host: str = "host-1") -> dict:
    return {"id": agent_id, "name": name, "state": state, "host": {"id": host, "state": "RUNNING"}}


def one(a: dict) -> str:
    return json.dumps({"type": "AGENT_STATE", "source": "mngr/agents", "agent": a})


def full(*agents: dict) -> str:
    return json.dumps({"type": "AGENTS_FULL_STATE", "source": "mngr/agents", "agents": list(agents)})


def test_agent_state_events_add_and_clear_waiting():
    tracker = WaitingTracker()
    assert tracker.apply_line(one(agent("a1", "fixer", "WAITING")))
    assert tracker.waiting() == ("fixer",)
    assert tracker.apply_line(one(agent("a1", "fixer", "RUNNING")))
    assert tracker.waiting() == ()


def test_full_snapshot_replaces_everything_including_destroyed_agents():
    tracker = WaitingTracker()
    tracker.apply_line(one(agent("a1", "gone", "WAITING")))
    tracker.apply_line(full(agent("a2", "tests", "WAITING"), agent("a3", "docs", "RUNNING")))
    assert tracker.waiting() == ("tests",)


def test_same_agent_id_on_two_hosts_is_two_agents():
    tracker = WaitingTracker()
    tracker.apply_line(one(agent("a1", "local", "WAITING", host="laptop")))
    tracker.apply_line(one(agent("a1", "remote", "WAITING", host="modal")))
    assert tracker.waiting() == ("local", "remote")


def test_unchanged_state_reports_no_change():
    tracker = WaitingTracker()
    tracker.apply_line(one(agent("a1", "fixer", "WAITING")))
    assert not tracker.apply_line(one(agent("a1", "fixer", "WAITING")))


def test_garbage_and_other_events_are_ignored():
    tracker = WaitingTracker()
    for line in ["", "not json", "[]", json.dumps({"type": "AGENT_STATE_CHANGE", "new_state": "WAITING"})]:
        assert not tracker.apply_line(line)
    assert tracker.waiting() == ()


def test_removed_agent_stops_counting_right_away():
    tracker = WaitingTracker()
    tracker.apply_line(one(agent("a1", "fixer", "WAITING", host="laptop")))
    tracker.apply_line(one(agent("a1", "other", "WAITING", host="modal")))
    removed = {"type": "AGENT_REMOVED", "agent_id": "a1", "agent_name": "fixer", "host_id": "laptop"}
    assert tracker.apply_line(json.dumps(removed))
    assert tracker.waiting() == ("other",)


def test_unknown_state_is_not_waiting():
    tracker = WaitingTracker()
    tracker.apply_line(one(agent("a1", "fixer", "WAITING")))
    assert tracker.apply_line(one(agent("a1", "fixer", "UNKNOWN")))
    assert tracker.waiting() == ()
