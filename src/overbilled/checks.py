"""Compares invoices with the contract and decides what may become a finding.

Nothing a model says is taken over unchecked. Three of the five kinds are recomputed
completely from the ledger. For price and discount the code confirms that the clause exists,
that it prints the claimed number, and that the invoice really deviates from it. Whether the
clause applies to this product on this date is the one thing left to the model.
"""

from decimal import Decimal

from overbilled.claims import Claim, Finding, Kind, LineTerms
from overbilled.contracts import ContractBook
from overbilled.ledger import Invoice, Ledger, Line
from overbilled.money import numbers_in


class Rejected(ValueError):
    """The evidence does not hold. The message tells the agent why."""


def check(claim: Claim, invoice: Invoice, ledger: Ledger, book: ContractBook) -> Finding:
    if claim.kind == Kind.DUPLICATE:
        amount, evidence = _duplicate(claim, invoice, ledger)
        claim = claim.model_copy(update={"line_no": None})  # it concerns the whole invoice
    elif claim.kind == Kind.ARITHMETIC:
        amount, evidence = _arithmetic(claim, invoice)
    elif claim.kind == Kind.QUANTITY:
        amount, evidence = _quantity(_line(claim, invoice), invoice, ledger)
    elif claim.kind == Kind.PRICE:
        amount, evidence = _price(claim, _line(claim, invoice), invoice, book)
    else:
        amount, evidence = _discount(claim, _line(claim, invoice), invoice, book)
    if amount <= 0:
        raise Rejected("This would not have cost the buyer anything.")
    return Finding(claim=claim, overcharge=amount, evidence=evidence)


def compare(
    terms: LineTerms, invoice: Invoice, ledger: Ledger, book: ContractBook
) -> list[Finding]:
    """Turns what the contract says about a line into findings, if the invoice deviates."""
    line = _line(Claim(kind="price", line_no=terms.line_no, reason=""), invoice)
    price = Claim(
        kind="price",
        line_no=line.line_no,
        expected_unit_price=terms.agreed_unit_price,
        clause=terms.price_clause,
        reason=terms.reasoning,
    )
    discount = Claim(
        kind="discount",
        line_no=line.line_no,
        expected_discount_percent=terms.agreed_discount_percent,
        clause=terms.discount_clause,
        reason=terms.reasoning,
    )
    # The evidence has to hold even where the invoice is correct. Otherwise a line could be
    # passed as checked with a price that is written nowhere.
    _cited("price_clause", price, invoice, book, terms.agreed_unit_price)
    if not 0 <= terms.agreed_discount_percent < 100:
        raise Rejected("agreed_discount_percent must be between 0 and 100.")
    if terms.agreed_discount_percent:
        _cited("discount_clause", discount, invoice, book, terms.agreed_discount_percent)
    claims = []
    if line.unit_price > terms.agreed_unit_price:
        claims.append(price)
    if line.discount_percent < terms.agreed_discount_percent:
        claims.append(discount)
    return [check(claim, invoice, ledger, book) for claim in claims]


def _line(claim: Claim, invoice: Invoice) -> Line:
    line = invoice.line(claim.line_no)
    if line is None:
        numbers = ", ".join(str(line.line_no) for line in invoice.lines)
        raise Rejected(f"Give the line_no this is about. The invoice has lines {numbers}.")
    return line


def _price(claim: Claim, line: Line, invoice: Invoice, book: ContractBook) -> tuple[Decimal, str]:
    expected = claim.expected_unit_price
    if expected is None:
        raise Rejected("expected_unit_price is missing.")
    clause = _cited("price_clause", claim, invoice, book, expected)
    if line.unit_price <= expected:
        raise Rejected(f"The invoice charges {line.unit_price}, which is not above {expected}.")
    return line.total_at() - line.total_at(unit_price=expected), clause


def _discount(
    claim: Claim, line: Line, invoice: Invoice, book: ContractBook
) -> tuple[Decimal, str]:
    expected = claim.expected_discount_percent
    if expected is None:
        raise Rejected("expected_discount_percent is missing.")
    if not 0 < expected < 100:
        raise Rejected("expected_discount_percent must be between 0 and 100.")
    clause = _cited("discount_clause", claim, invoice, book, expected)
    if line.discount_percent >= expected:
        raise Rejected(f"The invoice already gives {line.discount_percent}% on this line.")
    return line.total_at() - line.total_at(discount_percent=expected), clause


def _cited(field: str, claim: Claim, invoice: Invoice, book: ContractBook, number: Decimal) -> str:
    """The text of the cited clause, if it prints the number. Errors name the field to fix."""
    clause = book.find(invoice.supplier_id, (claim.clause or "").strip(" []"))
    if clause is None:
        raise Rejected(
            f"{field} is {claim.clause!r}, which is not a clause of this contract. Write only "
            f"the number of the one clause that prints {number}."
        )
    if number not in numbers_in(clause.text, clause.language):
        raise Rejected(
            f"{field} is {clause.clause}, but that clause does not contain the number {number}. "
            "Take the number exactly as it is printed, or name the clause that prints it."
        )
    return f"{clause.document}, {clause.clause}: {clause.text}"


def _quantity(line: Line, invoice: Invoice, ledger: Ledger) -> tuple[Decimal, str]:
    delivered = ledger.delivered(invoice.supplier_id, invoice.order_no, line.description)
    if delivered >= line.quantity:
        raise Rejected(f"All {line.quantity} units were delivered (total {delivered}).")
    return (
        line.total_at() - line.total_at(quantity=delivered),
        f"Order {invoice.order_no}: {delivered} delivered, {line.quantity} invoiced",
    )


def _duplicate(claim: Claim, invoice: Invoice, ledger: Ledger) -> tuple[Decimal, str]:
    numbers = ledger.invoices_for_order(invoice.supplier_id, invoice.order_no)
    earlier = numbers[: numbers.index(invoice.invoice_no)]
    if claim.other_invoice_no not in earlier:
        found = ", ".join(earlier) or "none"
        raise Rejected(
            f"A duplicate is an earlier invoice for the same order {invoice.order_no}. "
            f"Earlier invoices for it: {found}. Equal goods in another order are not a duplicate."
        )
    return invoice.net_total, f"Order {invoice.order_no} was already on {claim.other_invoice_no}"


def _arithmetic(claim: Claim, invoice: Invoice) -> tuple[Decimal, str]:
    if claim.line_no is not None:
        line = _line(claim, invoice)
        printed, correct = line.line_total, line.total_at()
        subject = f"Line {line.line_no}"
    else:
        printed = invoice.net_total
        correct = sum((line.line_total for line in invoice.lines), Decimal(0))
        subject = "Net total"
    if printed == correct:
        raise Rejected(f"{subject} is correct: {printed}.")
    return printed - correct, f"{subject}: {printed} printed, {correct} computed"
