"""The auditor without a language model, as a yardstick for the agent.

It does what plain code does well: arithmetic, deliveries and repeated orders. For prices it
looks for the clause whose words best match the invoice line and takes the amounts printed
next to the product name. It does not try to understand conditions, dates or amendments.
"""

import re
from decimal import Decimal

from overbilled.checks import Rejected, check
from overbilled.claims import Claim, Finding, Kind
from overbilled.contracts import ContractBook, terms
from overbilled.ledger import Invoice, Ledger, Line
from overbilled.money import numbers_in

_AMOUNT = re.compile(r"[\d.,]*\d TL")


# Kinds that code decides completely. No model is needed for them.
CERTAIN = {Kind.DUPLICATE, Kind.ARITHMETIC, Kind.QUANTITY}


def audit_with_rules(invoice: Invoice, ledger: Ledger, book: ContractBook) -> list[Finding]:
    claims = []
    earlier = ledger.invoices_for_order(invoice.supplier_id, invoice.order_no)
    if earlier[0] != invoice.invoice_no:
        claims.append(_claim("duplicate", other_invoice_no=earlier[0]))
    else:  # a repeated invoice is wrong as a whole, so its lines are not judged as well
        claims.append(_claim("arithmetic"))
        for line in invoice.lines:
            claims.append(_claim("arithmetic", line_no=line.line_no))
            claims.append(_claim("quantity", line_no=line.line_no))
            claims += _price_claims(line, invoice, book)
    findings = []
    for claim in claims:
        try:
            findings.append(check(claim, invoice, ledger, book))
        except Rejected:
            continue
    return findings


def _claim(kind: str, **details) -> Claim:
    return Claim(kind=kind, reason="Found by a fixed rule.", **details)


def _price_claims(line: Line, invoice: Invoice, book: ContractBook) -> list[Claim]:
    words = set(terms(line.description))
    best, prices, number = 0.5, set[Decimal](), ""
    for clause in book.of(invoice.supplier_id):
        for passage in clause.text.splitlines():
            amounts = {
                value
                for text in _AMOUNT.findall(passage)
                for value in numbers_in(text, clause.language)
            }
            match = len(words & set(terms(passage))) / len(words)
            # Later clauses win a tie, so an amendment replaces the original price.
            if amounts and match >= best:
                best, prices, number = match, amounts, clause.clause
    # Any amount next to the product may be the agreed one, so only a higher price is suspect.
    if not prices or line.unit_price <= max(prices):
        return []
    return [_claim("price", line_no=line.line_no, expected_unit_price=max(prices), clause=number)]


def combine(by_rules: list[Finding], by_agent: list[Finding]) -> list[Finding]:
    """Code for what can be computed, the agent only for what has to be read."""
    certain = [finding for finding in by_rules if finding.claim.kind in CERTAIN]
    if any(finding.claim.kind == Kind.DUPLICATE for finding in certain):
        return certain
    return certain + [finding for finding in by_agent if finding.claim.kind not in CERTAIN]
