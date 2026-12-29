"""The review screen. Start with: streamlit run app/main.py"""

from decimal import Decimal

import streamlit as st

from overbilled.agent import Audit
from overbilled.config import Settings
from overbilled.ledger import Invoice
from overbilled.letters import write_letter
from overbilled.model import LiteLLMModel
from overbilled.service import Auditor
from overbilled.store import AuditStore
from overbilled.world import ensure_world

KINDS = {
    "price": "Price above the contract",
    "discount": "Agreed discount missing",
    "quantity": "More invoiced than delivered",
    "duplicate": "Order invoiced twice",
    "arithmetic": "Totals do not add up",
}
PROBLEMS = {
    "step_limit": "The agent ran out of steps",
    "stuck": "The agent stopped without finishing",
    "failed": "The model failed",
}


@st.cache_resource
def services() -> tuple[Settings, AuditStore]:
    settings = Settings()
    ensure_world(settings.data_path, "dev")
    return settings, AuditStore(settings.data_path / "audits.sqlite")


def auditor(use_agent: bool) -> Auditor:
    settings, _ = services()
    model = LiteLLMModel(settings) if use_agent else None
    return Auditor(ensure_world(settings.data_path, "dev"), settings, model)


def state_of(number: str, audits: dict[str, tuple[int, Audit]]) -> str:
    if number not in audits:
        return "not audited"
    audit_id, audit = audits[number]
    if audit.status != "completed":
        return "incomplete"
    if not audit.findings:
        return "nothing found"
    waiting = len(audit.findings) - len(services()[1].decisions(audit_id))
    return f"{waiting} to decide" if waiting else "decided"


def show_invoice(invoice: Invoice) -> None:
    st.subheader(invoice.supplier)
    st.caption(f"{invoice.invoice_no}, issued {invoice.issue_date} for order {invoice.order_no}")
    st.dataframe(
        [
            {
                "#": line.line_no,
                "Description": line.description,
                "Quantity": f"{line.quantity} {line.unit}",
                "Unit price": f"{line.unit_price:,.2f}",
                "Discount": f"{line.discount_percent.normalize():f}%",
                "Total": f"{line.line_total:,.2f}",
            }
            for line in invoice.lines
        ],
        hide_index=True,
        width="stretch",
    )
    st.markdown(
        f"Net total **{invoice.net_total:,.2f} TL**, with VAT {invoice.gross_total:,.2f} TL"
    )
    if invoice.note:
        st.text(f"Note on the invoice: {invoice.note}")


def show_findings(invoice: Invoice, audit_id: int, audit: Audit, language: str) -> None:
    _, store = services()
    if audit.status != "completed":
        lines = ", ".join(map(str, audit.unread_lines))
        st.warning(f"{PROBLEMS[audit.status]}. Prices of these lines are unchecked: {lines}.")
        if audit.error:
            st.caption(audit.error[:500])
    if not audit.findings:
        if audit.status == "completed":
            st.success("No deviation found.")
        return
    decisions = store.decisions(audit_id)
    for position, finding in enumerate(audit.findings):
        line = f" (line {finding.claim.line_no})" if finding.claim.line_no else ""
        with st.container(border=True):
            st.markdown(f"**{KINDS[finding.claim.kind]}{line}: {finding.overcharge:,.2f} TL**")
            st.text(finding.claim.reason)
            st.text(f"Evidence: {finding.evidence}")
            if position in decisions:
                st.caption(f"You {decisions[position]} this finding.")
            approve, reject = st.columns(2)
            if approve.button("Approve", key=f"approve-{audit_id}-{position}", width="stretch"):
                store.decide(audit_id, position, "approved")
                st.rerun()
            if reject.button("Reject", key=f"reject-{audit_id}-{position}", width="stretch"):
                store.decide(audit_id, position, "rejected")
                st.rerun()

    approved = [f for i, f in enumerate(audit.findings) if decisions.get(i) == "approved"]
    if len(decisions) < len(audit.findings):
        st.info("The letter to the supplier appears once you have decided on every finding.")
    elif approved:
        total = sum((finding.overcharge for finding in approved), Decimal(0))
        subject, body = write_letter(invoice, approved, language)
        st.markdown(f"#### Objection over {total:,.2f} TL")
        st.caption("Nothing is sent. Copy the letter if you want to use it.")
        st.code(f"{subject}\n\n{body}", language=None, wrap_lines=True)


def show_steps(audit: Audit) -> None:
    if not audit.steps:
        return
    tokens = audit.prompt_tokens + audit.completion_tokens
    title = (
        f"What the agent did: {len(audit.steps)} steps, {audit.seconds:.0f} s, {tokens:,} tokens"
    )
    with st.expander(title):
        for number, step in enumerate(audit.steps, start=1):
            st.markdown(f"**{number}. {step.tool or 'no tool called'}**")
            if step.said:
                st.text(step.said)
            if not step.tool:
                continue
            st.code(step.arguments, language="json", wrap_lines=True)
            st.code(step.result, language=None, wrap_lines=True)


def main() -> None:
    st.set_page_config(page_title="Overbilled", layout="wide")
    st.title("Overbilled")
    st.caption("Checks supplier invoices against contracts. All companies here are invented.")
    _, store = services()
    reader = auditor(use_agent=False)
    audits = store.latest()

    with st.sidebar:
        # The state is not part of the options: when a label changes, the browser loses the choice.
        number = st.selectbox("Invoice", reader.ledger.invoice_numbers())
        st.caption(f"This invoice: {state_of(number, audits)}")
        use_agent = st.toggle(
            "Read the contract with the agent",
            value=True,
            help="Needs a running model. Without it, only fixed rules check the invoice.",
        )
        start = st.button("Audit this invoice", type="primary", width="stretch")
        if audits:
            st.markdown("**Audited so far**")
            st.dataframe(
                [{"Invoice": n, "State": state_of(n, audits)} for n in sorted(audits)],
                hide_index=True,
                width="stretch",
            )

    invoice = reader.invoice(number)
    if start:
        with st.spinner("Auditing..."):
            store.save(auditor(use_agent).audit(number))
        st.rerun()

    clauses = reader.book.of(invoice.supplier_id)
    left, right = st.columns([6, 5], gap="medium")
    with left:
        show_invoice(invoice)
        with st.expander("Contract"):
            for clause in clauses:
                st.text(f"{clause.document}, {clause.clause}\n{clause.text}")
    with right:
        st.subheader("Findings")
        if number in audits:
            audit_id, audit = audits[number]
            st.caption(f"Audited by {audit.auditor}")
            show_findings(invoice, audit_id, audit, clauses[0].language)
            show_steps(audit)
        else:
            st.info("This invoice has not been audited yet.")


main()
