"""The objection to the supplier. A template, not a model: every number in it was checked."""

from decimal import Decimal

from overbilled.claims import Finding
from overbilled.ledger import Invoice
from overbilled.money import format_amount

_WORDS = {
    "en": {
        "subject": "Objection to invoice {number}",
        "opening": "Dear Sir or Madam,\n\nWhile checking invoice {number} of {date} "
        "(order {order}), we found the following:",
        "closing": "In total, {total} TL excluding VAT was charged too much. "
        "Please send us a corrected invoice.\n\nKind regards",
        "price": "Line {line}, {item}: {billed} TL was charged per unit, "
        "but {agreed} TL was agreed (clause {clause}).",
        "discount": "Line {line}, {item}: the discount of {agreed}% from clause {clause} "
        "was not fully applied.",
        "quantity": "Line {line}, {item}: more units were invoiced than delivered.",
        "duplicate": "The same order was already invoiced with {other}.",
        "arithmetic": "The printed totals do not match the invoice lines.",
        "amount": "Difference: {amount} TL",
    },
    "tr": {
        "subject": "{number} numaralı faturaya itiraz",
        "opening": "Sayın Yetkili,\n\n{date} tarihli {number} numaralı faturanın "
        "({order} numaralı sipariş) kontrolünde aşağıdaki farklar tespit edilmiştir:",
        "closing": "KDV hariç toplam {total} TL fazla fatura edilmiştir. "
        "Düzeltilmiş faturayı tarafımıza iletmenizi rica ederiz.\n\nSaygılarımızla",
        "price": "{line}. satır, {item}: birim fiyat {billed} TL olarak faturalanmıştır; "
        "kararlaştırılan fiyat {agreed} TL'dir (madde {clause}).",
        "discount": "{line}. satır, {item}: {clause} maddesindeki %{agreed} indirim "
        "tam olarak uygulanmamıştır.",
        "quantity": "{line}. satır, {item}: teslim edilenden fazla miktar faturalanmıştır.",
        "duplicate": "Aynı sipariş daha önce {other} numaralı fatura ile faturalanmıştır.",
        "arithmetic": "Yazılı toplamlar fatura satırlarıyla uyuşmamaktadır.",
        "amount": "Fark: {amount} TL",
    },
}


def write_letter(invoice: Invoice, findings: list[Finding], language: str) -> tuple[str, str]:
    """Subject and body for the findings that a person has approved."""
    words = _WORDS[language]
    facts = {
        "number": invoice.invoice_no,
        "date": invoice.issue_date,
        "order": invoice.order_no,
        "total": format_amount(sum((f.overcharge for f in findings), Decimal(0)), language),
    }
    points = []
    for finding in findings:
        claim, line = finding.claim, invoice.line(finding.claim.line_no)
        agreed = claim.expected_discount_percent
        text = words[claim.kind].format(
            line=claim.line_no,
            item=line.description if line else "",
            billed=format_amount(line.unit_price, language) if line else "",
            agreed=format_amount(claim.expected_unit_price, language)
            if claim.expected_unit_price is not None and claim.kind == "price"
            else (f"{agreed.normalize():f}" if agreed is not None else ""),
            clause=claim.clause,
            other=claim.other_invoice_no,
        )
        amount = words["amount"].format(amount=format_amount(finding.overcharge, language))
        points.append(f"- {text} {amount}")
    body = "\n\n".join(
        [words["opening"].format(**facts), "\n".join(points), words["closing"].format(**facts)]
    )
    return words["subject"].format(**facts), body
