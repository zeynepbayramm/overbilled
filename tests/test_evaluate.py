from decimal import Decimal

import pytest

from overbilled.agent import Audit
from overbilled.claims import Claim, Finding
from overbilled.cli import main
from overbilled.evaluate import Case, interval, load_cases, report, run, score
from overbilled.rules import combine


def finding(kind, line_no=None, overcharge="10") -> Finding:
    claim = Claim(kind=kind, line_no=line_no, reason="")
    return Finding(claim=claim, overcharge=Decimal(overcharge), evidence="")


FAULTY = Case(
    invoice_no="A", case="price", truth={"kind": "price", "line_no": 1, "overcharge": "10"}
)
CLEAN = Case(invoice_no="B", case="plain", truth=None)


def test_a_score_counts_findings_and_money_separately():
    right = score([FAULTY, CLEAN], {"A": [finding("price", 1)], "B": []})
    assert (right.found, right.false_findings, right.accused) == (1, 0, 0)
    assert right.money_share == 1.0
    wrong_amount = score([FAULTY], {"A": [finding("price", 1, "9")]})
    assert (wrong_amount.found, wrong_amount.money_share) == (1, 0.0)
    wrong_line = score([FAULTY, CLEAN], {"A": [finding("price", 2)], "B": [finding("quantity", 1)]})
    assert (wrong_line.found, wrong_line.false_findings, wrong_line.accused) == (0, 2, 1)
    assert wrong_line.by_case == {"plain": (0, 1), "price": (0, 1)}


def test_an_unfinished_audit_of_a_correct_invoice_is_no_success():
    result = score([CLEAN], {"B": []}, incomplete={"B"})
    assert (result.accused, result.by_case) == (0, {"plain": (0, 1)})


def test_the_interval_is_wide_for_few_cases():
    low, high = interval(28, 28)
    assert 0.87 < low < 0.89 and high == pytest.approx(1)


def test_combining_takes_computed_kinds_from_code_only():
    rules = [finding("arithmetic"), finding("price", 1)]
    agent = [finding("quantity", 2), finding("discount", 3)]
    assert [f.claim.kind for f in combine(rules, agent)] == ["arithmetic", "discount"]


def test_an_interrupted_run_goes_on_where_it_stopped(tmp_path):
    asked = []

    def audit(number):
        asked.append(number)
        status = "failed" if len(asked) == 2 else "completed"
        return Audit(invoice_no=number, auditor="x", status=status)

    log = tmp_path / "runs" / "log.jsonl"
    for _ in range(2):
        audits = run([FAULTY, CLEAN], audit, log, lambda *_: None)
    assert asked == ["A", "B", "B"]  # only the failed one was repeated
    assert audits["B"].status == "completed"


def test_the_rules_accuse_nobody_and_find_what_can_be_computed(auditor, world):
    cases = load_cases(world)
    found = {c.invoice_no: auditor.with_rules(c.invoice_no).findings for c in cases}
    result = score(cases, found)
    assert result.false_findings == 0
    for kind in ("invoiced twice", "more than delivered", "wrong arithmetic"):
        assert result.by_case[kind] == (4, 4)


def test_the_report_names_incomplete_audits():
    audits = [Audit(invoice_no="A", auditor="x", status="stuck", seconds=2)]
    text = report("Title", {"Agent": score([FAULTY], {"A": []})}, audits)
    assert "0 of 1" in text and "did not complete: 1" in text


def test_the_quality_gate(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OVERBILLED_DATA_PATH", str(tmp_path))
    assert main(["eval", "--rules", "--min-found", "0.5"]) == 0
    assert main(["eval", "--rules", "--min-found", "0.9"]) == 1
    assert main(["audit", "nonsense", "--rules"]) == 1
    assert "no invoice nonsense" in capsys.readouterr().err
