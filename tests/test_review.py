from pathlib import Path

import pytest
import streamlit as st
from conftest import ScriptedModel, call
from streamlit.testing.v1 import AppTest

from overbilled.config import Settings
from overbilled.letters import write_letter
from overbilled.service import Auditor
from overbilled.store import AuditStore


@pytest.fixture(autouse=True)
def fresh_app():
    st.cache_resource.clear()


APP = str(Path(__file__).parent.parent / "app" / "main.py")


@pytest.mark.parametrize(
    "kind",
    ["amended price too early", "invoiced twice", "more than delivered", "wrong arithmetic"],
)
@pytest.mark.parametrize("language", ["en", "tr"])
def test_a_letter_states_the_checked_amount(world, case_of, kind, language):
    case = case_of(kind)
    truth = {key: value for key, value in case.truth.items() if key != "overcharge"}
    model = ScriptedModel(
        call("report_finding", reason="", **truth),
        call("report_finding", reason="", **truth),
        call("finish", summary="done"),
    )
    auditor = Auditor(world, Settings(_env_file=None), model)
    audit = auditor.audit(case.invoice_no)
    assert len(audit.findings) == 1
    subject, body = write_letter(auditor.invoice(case.invoice_no), audit.findings, language)
    amount = f"{case.overcharge:,.2f}"
    if language == "tr":
        amount = amount.translate(str.maketrans(",.", ".,"))
    assert case.invoice_no in subject
    assert body.count(amount) == 2  # the point and the total
    assert "None" not in body


def test_a_duplicate_does_not_need_the_model(world, case_of):
    model = ScriptedModel(call("finish", summary=""))
    audit = Auditor(world, Settings(_env_file=None), model).audit(
        case_of("invoiced twice").invoice_no
    )
    assert len(audit.findings) == 1
    assert model.seen == []


def test_decisions_can_be_changed_and_belong_to_one_audit(tmp_path, auditor, case_of):
    store = AuditStore(tmp_path / "audits.sqlite")
    number = case_of("invoiced twice").invoice_no
    first = store.save(auditor.audit(number))
    store.decide(first, 0, "approved")
    store.decide(first, 0, "rejected")
    assert store.decisions(first) == {0: "rejected"}
    second = store.save(auditor.audit(number))
    assert store.latest()[number][0] == second
    assert store.decisions(second) == {}


def test_nothing_is_written_to_a_supplier_before_a_person_decided(tmp_path, monkeypatch, case_of):
    monkeypatch.setenv("OVERBILLED_DATA_PATH", str(tmp_path))
    app = AppTest.from_file(APP, default_timeout=30).run()
    number = case_of("invoiced twice").invoice_no
    app.selectbox[0].set_value(number).run()
    app.toggle[0].set_value(False).run()
    app.button[0].click().run()
    assert not app.exception
    assert app.selectbox[0].value == number
    assert not any("itiraz" in code.value or "Objection" in code.value for code in app.code)
    next(button for button in app.button if button.label == "Approve").click().run()
    assert not app.exception
    assert any("itiraz" in code.value or "Objection" in code.value for code in app.code)


def test_the_app_shows_a_model_failure_instead_of_a_clean_result(tmp_path, monkeypatch, case_of):
    monkeypatch.setenv("OVERBILLED_DATA_PATH", str(tmp_path))
    monkeypatch.setenv("OVERBILLED_OLLAMA_BASE_URL", "http://127.0.0.1:9")
    app = AppTest.from_file(APP, default_timeout=60).run()
    number = case_of("plain").invoice_no
    app.selectbox[0].set_value(number).run()
    app.button[0].click().run()
    assert not app.exception
    assert app.selectbox[0].value == number
    assert not app.success
    assert "The model failed" in app.warning[0].value
