"""Which agents are waiting, folded from the event stream ``mngr observe`` writes.

``mngr observe`` appends one JSON object per line to
``<host dir>/events/mngr/agents/events.jsonl``:

- ``AGENTS_FULL_STATE``: every agent, at startup and every five minutes. It
  replaces everything known so far.
- ``AGENT_STATE``: one agent's full details, whenever its host shows activity.
- ``AGENT_REMOVED``: an agent was destroyed.

mngr's ``ObserveEventFollower`` delivers these lines starting from the last
full snapshot, so folding them in order gives the current picture.
"""

from __future__ import annotations

import json

WAITING = "WAITING"
AGENT_STATE = "AGENT_STATE"
AGENTS_FULL_STATE = "AGENTS_FULL_STATE"
AGENT_REMOVED = "AGENT_REMOVED"


def _instance_key(agent_id: object, host_id: object) -> str:
    # Agent ids are unique per host, not globally, so key on both, as mngr does.
    return f"{agent_id}@{host_id}"


def _agent_key(agent: dict) -> str:
    host = agent.get("host")
    return _instance_key(agent.get("id"), host.get("id") if isinstance(host, dict) else None)


class WaitingTracker:
    def __init__(self) -> None:
        self._agents: dict[str, tuple[str, str]] = {}

    def apply_line(self, line: str) -> bool:
        """Fold one event line in. Returns True if the set of waiting agents changed."""
        try:
            record = json.loads(line)
        except ValueError:
            return False
        if not isinstance(record, dict):
            return False
        before = self.waiting()
        kind = record.get("type")
        if kind == AGENTS_FULL_STATE:
            agents = record.get("agents")
            self._agents = {}
            for agent in agents if isinstance(agents, list) else []:
                self._remember(agent)
        elif kind == AGENT_STATE:
            self._remember(record.get("agent"))
        elif kind == AGENT_REMOVED:
            self._agents.pop(_instance_key(record.get("agent_id"), record.get("host_id")), None)
        else:
            return False
        return self.waiting() != before

    def _remember(self, agent: object) -> None:
        if not isinstance(agent, dict) or agent.get("id") is None:
            return
        self._agents[_agent_key(agent)] = (str(agent.get("name", "unknown")), str(agent.get("state", "")))

    def waiting(self) -> tuple[str, ...]:
        """Names of the agents waiting for you, sorted."""
        return tuple(sorted(name for name, state in self._agents.values() if state == WAITING))
