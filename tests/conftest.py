import json
from decimal import Decimal
from pathlib import Path

import pytest

from overbilled.config import Settings
from overbilled.evaluate import load_cases
from overbilled.model import Reply, ToolCall
from overbilled.money import numbers_in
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


def terms_of(auditor, case, line_no, **changes) -> dict:
    """The right reading of one line, taken from the label or, for correct lines, the invoice."""
    invoice, truth = auditor.invoice(case.invoice_no), case.truth or {}
    line = invoice.line(line_no)
    right = truth if truth.get("line_no") == line_no else {}
    price = Decimal(right.get("expected_unit_price", line.unit_price))
    percent = Decimal(right.get("expected_discount_percent", line.discount_percent))
    return {
        "line_no": line_no,
        "reasoning": "as printed",
        "agreed_unit_price": float(price),
        "price_clause": _clause_with(auditor, invoice, line, price),
        "agreed_discount_percent": float(percent),
        "discount_clause": _clause_with(auditor, invoice, line, percent) if percent else "none",
        **changes,
    }


def _clause_with(auditor, invoice, line, number) -> str:
    clauses = auditor.book.search(invoice.supplier_id, line.description, 20)
    return next(c.clause for c in clauses if number in numbers_in(c.text, c.language))


def record(auditor, case, *lines, **changes) -> Reply:
    """One reply that records the given lines, or all of them."""
    lines = lines or [line.line_no for line in auditor.invoice(case.invoice_no).lines]
    calls = [call("record_line", **terms_of(auditor, case, n, **changes)) for n in lines]
    return Reply(tool_calls=[c for reply in calls for c in reply.tool_calls])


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
