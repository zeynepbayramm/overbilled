from decimal import Decimal

import pytest

from overbilled.checks import Rejected, check
from overbilled.claims import Claim


def claim_of(case, **changes) -> Claim:
    truth = {key: value for key, value in case.truth.items() if key != "overcharge"}
    return Claim(reason="", **{**truth, **changes})


@pytest.fixture
def judge(auditor):
    def run(case, claim):
        return check(claim, auditor.invoice(case.invoice_no), auditor.ledger, auditor.book)

    return run


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"clause": "99.9"}, "Name the clause"),
        ({"clause": None}, "Name the clause"),
        ({"expected_unit_price": Decimal("0.17")}, "does not contain"),
        ({"expected_unit_price": None}, "missing"),
        ({"line_no": 42}, "The invoice has lines"),
    ],
)
def test_a_price_claim_needs_a_clause_that_prints_the_price(judge, case_of, changes, message):
    case = case_of("price above contract")
    with pytest.raises(Rejected, match=message):
        judge(case, claim_of(case, **changes))


def test_a_clause_of_another_supplier_is_no_evidence(auditor):
    # Clause numbers repeat between contracts, so the supplier has to decide which one counts.
    texts = {auditor.book.find(supplier, "4.1").text for supplier in ("S01", "S02", "S03")}
    assert len(texts) == 3


def test_a_discount_that_was_given_cannot_be_claimed(judge, case_of):
    case = case_of("order discount missing")
    with pytest.raises(Rejected, match="between 0 and 100"):
        judge(case, claim_of(case, expected_discount_percent=Decimal(0)))


def test_delivery_in_parts_is_not_a_shortage(judge, case_of):
    with pytest.raises(Rejected, match="were delivered"):
        judge(case_of("trap: delivered in parts"), Claim(kind="quantity", line_no=1, reason=""))


def test_a_standing_order_is_not_a_duplicate(judge, auditor, case_of):
    case = case_of("trap: standing order")
    for number in auditor.ledger.invoice_numbers():
        with pytest.raises(Rejected, match="same order"):
            judge(case, Claim(kind="duplicate", other_invoice_no=number, reason=""))


def test_the_first_of_two_invoices_is_not_the_duplicate(auditor, case_of):
    second = case_of("invoiced twice")
    first = auditor.invoice(second.truth["other_invoice_no"])
    claim = Claim(kind="duplicate", other_invoice_no=second.invoice_no, reason="")
    with pytest.raises(Rejected):
        check(claim, first, auditor.ledger, auditor.book)


def test_correct_totals_cannot_be_disputed(judge, case_of):
    for line in (None, 1):
        with pytest.raises(Rejected, match="is correct"):
            judge(case_of("plain"), Claim(kind="arithmetic", line_no=line, reason=""))
