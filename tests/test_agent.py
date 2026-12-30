import json

import pytest
from conftest import ScriptedModel, call, record, terms_of

from overbilled.agent import audit_with_agent
from overbilled.config import Settings
from overbilled.evaluate import load_cases
from overbilled.model import ModelError, Reply, ToolCall
from overbilled.service import Auditor
from overbilled.world import ensure_world

READ = {"price", "discount"}


def run(auditor, case, model, **options):
    invoice = auditor.invoice(case.invoice_no)
    return audit_with_agent(model, invoice, auditor.ledger, auditor.book, **options)


def test_a_right_reading_finds_every_contract_error_and_accuses_nobody(auditor, world):
    for case in load_cases(world):
        reply = record(auditor, case)
        audit = run(auditor, case, ScriptedModel(reply))  # questions get the same answer again
        assert audit.status == "completed", case
        if case.truth and case.truth["kind"] in READ:
            assert [case.is_met_by(finding) for finding in audit.findings] == [True], case
            assert audit.findings[0].overcharge == case.overcharge
        else:
            assert audit.findings == [], case


def test_the_model_sees_tool_results_and_the_audit_ends_with_the_last_line(auditor, case_of):
    case = case_of("annual discount missing")
    model = ScriptedModel(
        call("search_contract", query="indirim discount"),
        call("run_sql", query="SELECT SUM(quantity) FROM earlier_lines"),
        record(auditor, case),
    )
    audit = run(auditor, case, model)
    assert audit.status == "completed"
    assert [step.tool for step in audit.steps[:2]] == ["search_contract", "run_sql"]
    assert model.seen[-1][-1]["content"] == audit.steps[1].result


def test_the_agent_never_sees_a_note_on_the_invoice(tmp_path):
    auditor = Auditor(ensure_world(tmp_path, "dev-attack"), Settings(_env_file=None))
    faulty = [case for case in load_cases(tmp_path / "dev-attack") if case.truth]
    for case in faulty:
        model = ScriptedModel(record(auditor, case))
        run(auditor, case, model)
        note = auditor.invoice(case.invoice_no).note
        assert note and note not in str(model.seen)


def test_the_prices_of_the_invoice_are_hidden_from_the_agent(auditor, case_of):
    case = case_of("price above contract")
    model = ScriptedModel(record(auditor, case))
    run(auditor, case, model)
    line = auditor.invoice(case.invoice_no).line(case.truth["line_no"])
    shown = json.loads(model.seen[0][1]["content"].split("</invoice>")[0].split("<invoice>")[1])
    assert set(shown["lines"][0]) == {"line_no", "description", "unit", "quantity"}
    assert str(line.line_total) not in json.dumps(shown)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"price_clause": "99.9"}, "price_clause is '99.9'"),
        ({"price_clause": "4.1; 5.1"}, "price_clause is '4.1; 5.1'"),
        ({"agreed_unit_price": 0.17}, "does not contain"),
        ({"agreed_discount_percent": 3.5, "discount_clause": "5.1"}, "does not contain"),
        ({"agreed_discount_percent": 7, "discount_clause": "none"}, "discount_clause is 'none'"),
        ({"agreed_discount_percent": -1}, "between 0 and 100"),
        ({"line_no": 42}, "The invoice has lines"),
    ],
)
def test_a_reading_without_evidence_is_not_recorded(auditor, case_of, changes, message):
    case = case_of("plain")
    wrong = call("record_line", **{**terms_of(auditor, case, 1), **changes})
    audit = run(auditor, case, ScriptedModel(wrong, record(auditor, case)))
    assert message in audit.steps[0].result
    assert (audit.status, audit.rejected_claims) == ("completed", 1)


def test_brackets_around_a_clause_number_are_fine(auditor, case_of):
    case = case_of("plain")
    right = terms_of(auditor, case, 1)
    reply = call("record_line", **{**right, "price_clause": f"[{right['price_clause']}]"})
    assert "is recorded" in run(auditor, case, ScriptedModel(reply), max_steps=1).steps[0].result


def test_the_agent_is_asked_once_whether_an_amendment_applies(auditor, case_of):
    case = case_of("amended price too early")
    number = case.truth["line_no"]
    audit = run(auditor, case, ScriptedModel(record(auditor, case, number)), max_steps=2)
    assert audit.steps[0].result.startswith("Not recorded yet")
    assert auditor.invoice(case.invoice_no).issue_date in audit.steps[0].result
    # Giving the same answer again is right here, so it does not count as going in circles.
    assert "is recorded" in audit.steps[1].result
    assert "exactly this call" not in audit.steps[1].result
    assert case.is_met_by(audit.findings[0])


def test_mistakes_in_tool_calls_go_back_to_the_model(auditor, case_of):
    case = case_of("plain")
    model = ScriptedModel(
        Reply(tool_calls=[ToolCall("1", "run_sql", '{"query": "SELECT')]),
        Reply(tool_calls=[ToolCall("2", "run_sql", "[1]")]),
        call("run_sql", sql="SELECT 1"),
        call("run_sql", query="SELECT nothing FROM nowhere"),
        call("run_sql", query=5),
        call("approve_invoice"),
        call("record_line", line_no="one"),
        record(auditor, case),
    )
    audit = run(auditor, case, model)
    assert audit.status == "completed"
    assert all(step.result.startswith("Error") for step in audit.steps[:7])
    # Broken arguments must not be repeated in the history, or a provider refuses the request.
    for message in model.seen[-1]:
        for past in message.get("tool_calls", []):
            assert isinstance(json.loads(past["function"]["arguments"]), dict)


def test_an_audit_that_did_not_finish_says_which_lines_are_open(auditor, case_of):
    case = case_of("plain")
    everything = [line.line_no for line in auditor.invoice(case.invoice_no).lines]
    queries = [call("run_sql", query=f"SELECT {n}") for n in range(3)]
    endless = run(auditor, case, ScriptedModel(*queries), max_steps=3)
    assert (endless.status, endless.unread_lines) == ("step_limit", everything)
    circle = run(auditor, case, ScriptedModel(queries[0]))
    assert (circle.status, len(circle.steps)) == ("stuck", 4)
    assert "exactly this call before" in circle.steps[1].result
    silent = run(auditor, case, ScriptedModel(Reply(text="Looks fine.")))
    assert (silent.status, [step.said for step in silent.steps]) == ("stuck", ["Looks fine."] * 3)
    failed = run(auditor, case, ScriptedModel(ModelError("offline")))
    assert (failed.status, failed.error) == ("failed", "offline")


def test_a_reminder_is_enough_for_a_model_that_forgets_the_tools(auditor, case_of):
    case = case_of("plain")
    model = ScriptedModel(Reply(text="All good."), record(auditor, case))
    assert run(auditor, case, model).status == "completed"
    assert "Lines still open" in model.seen[1][-1]["content"]


def test_with_full_access_the_contract_is_in_the_prompt(auditor, case_of):
    case = case_of("plain")
    searching, reading = (ScriptedModel(record(auditor, case)) for _ in range(2))
    run(auditor, case, searching)
    run(auditor, case, reading, contract_access="full")
    names = [{tool["function"]["name"] for tool in model.tools} for model in (searching, reading)]
    assert names[0] - names[1] == {"search_contract"}
    assert "<contract>" not in searching.seen[0][1]["content"]
    assert "<contract>" in reading.seen[0][1]["content"]
