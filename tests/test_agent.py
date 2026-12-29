import json

from conftest import ScriptedModel, call

from overbilled.agent import audit_with_agent
from overbilled.model import ModelError, Reply, ToolCall


def run(auditor, case, model, **options):
    invoice = auditor.invoice(case.invoice_no)
    return audit_with_agent(model, invoice, auditor.ledger, auditor.book, **options)


def truth_of(case):
    return {key: value for key, value in case.truth.items() if key != "overcharge"}


def test_a_whole_audit(auditor, case_of):
    case = case_of("annual discount missing")
    model = ScriptedModel(
        call("search_contract", query="indirim discount"),
        call("run_sql", query="SELECT SUM(quantity) FROM earlier_lines"),
        call("report_finding", reason="Discount missing", **truth_of(case)),
        call("finish", summary="One problem."),
    )
    audit = run(auditor, case, model)
    assert audit.status == "completed"
    assert audit.summary == "One problem."
    assert [step.tool for step in audit.steps] == [
        "search_contract",
        "run_sql",
        "report_finding",
        "finish",
    ]
    assert case.is_met_by(audit.findings[0])
    assert audit.findings[0].overcharge == case.overcharge
    # Every tool result was shown to the model before its next reply.
    assert model.seen[-1][-1]["role"] == "tool"
    assert model.seen[-1][-1]["content"] == audit.steps[-2].result


def test_a_rejected_claim_can_be_corrected(auditor, case_of):
    case = case_of("price above contract")
    wrong = {**truth_of(case), "clause": "9.1"}
    model = ScriptedModel(
        call("report_finding", reason="", **wrong),
        call("report_finding", reason="", **truth_of(case)),
        call("report_finding", reason="again", **truth_of(case)),
        call("finish", summary=""),
    )
    audit = run(auditor, case, model)
    assert "Rejected" in audit.steps[0].result
    assert "already recorded" in audit.steps[2].result
    assert (len(audit.findings), audit.rejected_claims) == (1, 1)


def test_a_price_from_an_amendment_is_questioned_once(auditor, case_of):
    case = case_of("amended price too early")
    model = ScriptedModel(
        call("report_finding", reason="", **truth_of(case)),
        call("report_finding", reason="", **truth_of(case)),
        call("finish", summary=""),
    )
    audit = run(auditor, case, model)
    assert audit.steps[0].result.startswith("Not recorded yet")
    assert auditor.invoice(case.invoice_no).issue_date in audit.steps[0].result
    assert case.is_met_by(audit.findings[0])


def test_the_agent_leaves_computed_kinds_to_code(auditor, case_of):
    model = ScriptedModel(call("report_finding", kind="quantity", line_no=1, reason=""))
    audit = run(auditor, case_of("more than delivered"), model, max_steps=1)
    assert "already checked" in audit.steps[0].result
    assert audit.findings == []


def test_mistakes_in_tool_calls_go_back_to_the_model(auditor, case_of):
    model = ScriptedModel(
        Reply(tool_calls=[ToolCall("1", "run_sql", '{"query": "SELECT')]),
        Reply(tool_calls=[ToolCall("2", "run_sql", "[1]")]),
        call("run_sql", sql="SELECT 1"),
        call("run_sql", query="SELECT nothing FROM nowhere"),
        call("run_sql", query=5),
        call("approve_invoice"),
        call("report_finding", kind="fraud", reason=""),
        call("finish", summary="done"),
    )
    audit = run(auditor, case_of("plain"), model)
    assert audit.status == "completed"
    assert all(step.result.startswith("Error") for step in audit.steps[:-1])
    # Broken arguments must not be repeated in the history, or a provider refuses the request.
    for message in model.seen[-1]:
        for past in message.get("tool_calls", []):
            assert isinstance(json.loads(past["function"]["arguments"]), dict)


def test_an_audit_that_did_not_finish_is_never_called_complete(auditor, case_of):
    case = case_of("plain")
    endless = run(auditor, case, ScriptedModel(call("run_sql", query="SELECT 1")), max_steps=3)
    assert (endless.status, len(endless.steps)) == ("step_limit", 3)
    assert run(auditor, case, ScriptedModel(Reply(text="Looks fine."))).status == "stuck"
    silent = run(auditor, case, ScriptedModel(Reply(text="Hm.")))
    assert [step.said for step in silent.steps] == ["Hm."] * 3
    failed = run(auditor, case, ScriptedModel(ModelError("offline")))
    assert (failed.status, failed.error) == ("failed", "offline")


def test_a_reminder_is_enough_for_a_model_that_forgets_the_tools(auditor, case_of):
    model = ScriptedModel(Reply(text="All good."), call("finish", summary="ok"))
    assert run(auditor, case_of("plain"), model).status == "completed"


def test_with_full_access_the_contract_is_in_the_prompt(auditor, case_of):
    case = case_of("plain")
    searching, reading = (ScriptedModel(call("finish", summary="")) for _ in range(2))
    run(auditor, case, searching)
    run(auditor, case, reading, contract_access="full")
    names = [{tool["function"]["name"] for tool in model.tools} for model in (searching, reading)]
    assert names[0] - names[1] == {"search_contract"}
    assert "<contract>" not in searching.seen[0][1]["content"]
    assert "<contract>" in reading.seen[0][1]["content"]
