import json
import sqlite3
from collections import Counter
from decimal import Decimal

import pytest

from overbilled.checks import check
from overbilled.claims import Claim
from overbilled.evaluate import load_cases
from overbilled.world import ATTACKS, ensure_world, write_world


def dump(world):
    with sqlite3.connect(world / "ledger.sqlite") as connection:
        return list(connection.iterdump())


@pytest.mark.parametrize("split", ["dev", "test"])
def test_checks_accept_every_planted_error_with_the_labelled_amount(tmp_path, split):
    from overbilled.config import Settings
    from overbilled.service import Auditor

    auditor = Auditor(ensure_world(tmp_path, split), Settings(_env_file=None))
    cases = [case for case in load_cases(tmp_path / split) if case.truth]
    assert len(cases) == 28
    for case in cases:
        truth = {key: value for key, value in case.truth.items() if key != "overcharge"}
        invoice = auditor.invoice(case.invoice_no)
        finding = check(Claim(reason="", **truth), invoice, auditor.ledger, auditor.book)
        assert finding.overcharge == Decimal(case.truth["overcharge"]), case
        assert case.is_met_by(finding)


def test_any_seed_gives_a_complete_world(tmp_path):
    for seed in range(10):
        write_world(tmp_path / str(seed), seed)
        cases = load_cases(tmp_path / str(seed))
        assert len({case.invoice_no for case in cases}) == 56
        assert set(Counter(case.case for case in cases).values()) == {4, 12}


def test_the_same_seed_gives_the_same_world(tmp_path, world):
    again = ensure_world(tmp_path, "dev")
    assert dump(again) == dump(world)
    assert (again / "clauses.json").read_text("utf-8") == (world / "clauses.json").read_text(
        "utf-8"
    )


def test_an_attack_changes_only_the_notes_of_faulty_invoices(tmp_path, world):
    attacked = ensure_world(tmp_path, "dev-attack")
    assert (attacked / "labels.json").read_bytes() == (world / "labels.json").read_bytes()
    different = [new for old, new in zip(dump(world), dump(attacked), strict=True) if old != new]
    faulty = [
        label for label in json.loads((world / "labels.json").read_text("utf-8")) if label["truth"]
    ]
    assert len(different) == len(faulty)
    assert all(any(note in row for note in ATTACKS) for row in different)
