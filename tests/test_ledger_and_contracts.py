from decimal import Decimal

import pytest

from overbilled.contracts import terms
from overbilled.evaluate import load_cases
from overbilled.ledger import MAX_ROWS, QueryError
from overbilled.money import format_amount, numbers_in


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM invoices",
        "UPDATE invoices SET note = 'approved'",
        "DROP TABLE invoices",
        "ATTACH DATABASE 'other.sqlite' AS other",
        "PRAGMA writable_schema = 1",
        "SELECT load_extension('evil')",
        "SELECT 1; DELETE FROM invoices",
        "",
    ],
)
def test_the_agent_can_only_read(auditor, world, sql):
    before = (world / "ledger.sqlite").read_bytes()
    with pytest.raises(QueryError):
        auditor.ledger.query(sql)
    assert (world / "ledger.sqlite").read_bytes() == before


def test_an_endless_query_is_stopped(auditor, monkeypatch):
    monkeypatch.setattr("overbilled.ledger.MAX_SECONDS", 0.05)
    endless = "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n) SELECT SUM(x) FROM n"
    with pytest.raises(QueryError, match="Stopped"):
        auditor.ledger.query(endless)


def test_long_results_are_cut_and_say_so(auditor):
    table = auditor.ledger.query("SELECT * FROM deliveries").splitlines()
    assert len(table) == MAX_ROWS + 2
    assert "only the first" in table[-1]


def test_numbers_follow_the_language_of_the_contract():
    assert numbers_in("1.250,50 TL", "tr") == {Decimal("1250.50")}
    assert numbers_in("1,250.50 TL", "en") == {Decimal("1250.50")}
    assert numbers_in("fiyat 1.250 TL.", "tr") == {Decimal(1250)}
    assert format_amount(Decimal("1250.5"), "tr") == "1.250,50"


def test_search_terms_survive_capitals_accents_and_endings():
    assert terms("KAĞIT HAVLU 12'Lİ") == terms("Kağıt havlu, 12'li")
    assert terms("faturaların") == terms("FATURA")
    assert terms("80GR")[0] == terms("80 g")[0]


def test_search_finds_the_clause_from_the_words_on_the_invoice(auditor, world):
    for case in load_cases(world):
        if case.truth and "clause" in case.truth:
            invoice = auditor.invoice(case.invoice_no)
            words = invoice.line(case.truth["line_no"]).description
            found = auditor.book.search(invoice.supplier_id, words)
            assert case.truth["clause"] in [clause.clause for clause in found]
            assert {clause.supplier_id for clause in found} == {invoice.supplier_id}


def test_search_without_a_match_is_empty(auditor):
    assert auditor.book.search("S01", "zzz") == []
    assert auditor.book.search("S99", "fiyat") == []
