import json
from pathlib import Path

import pytest

from overbilled.config import Settings
from overbilled.evaluate import load_cases
from overbilled.model import Reply, ToolCall
from overbilled.service import Auditor
from overbilled.world import ensure_world


@pytest.fixture(scope="session")
def world(tmp_path_factory) -> Path:
    return ensure_world(tmp_path_factory.mktemp("data"), "dev")


@pytest.fixture
def auditor(world) -> Auditor:
    return Auditor(world, Settings(_env_file=None))


@pytest.fixture
def case_of(world):
    """The first labelled invoice of a kind, such as 'invoiced twice'."""
    return lambda name: next(case for case in load_cases(world) if case.case == name)


def call(name: str, **arguments) -> Reply:
    return Reply(tool_calls=[ToolCall(f"call-{name}", name, json.dumps(arguments))])


class ScriptedModel:
    """Gives prepared replies and remembers what it was shown."""

    name = "scripted"

    def __init__(self, *replies) -> None:
        self._replies = list(replies)
        self.seen: list[list[dict]] = []
        self.tools: list[dict] = []

    def reply(self, messages, tools):
        self.seen.append([dict(message) for message in messages])
        self.tools = tools
        reply = self._replies.pop(0) if len(self._replies) > 1 else self._replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply
