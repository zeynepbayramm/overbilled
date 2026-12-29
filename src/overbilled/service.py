"""One audit from invoice number to result. The command line and the app both use this."""

import time
from pathlib import Path

from overbilled.agent import Audit, audit_with_agent
from overbilled.config import Settings
from overbilled.contracts import ContractBook
from overbilled.ledger import Invoice, Ledger
from overbilled.model import Model
from overbilled.rules import audit_with_rules, combine


class Auditor:
    """Opens a world. Without a model, only the fixed rules run."""

    def __init__(self, world: Path, settings: Settings, model: Model | None = None) -> None:
        self.ledger = Ledger(world / "ledger.sqlite")
        self.book = ContractBook.load(world / "clauses.json")
        self.model = model
        self._settings = settings

    def invoice(self, number: str) -> Invoice:
        invoice = self.ledger.invoice(number)
        if invoice is None:
            raise KeyError(f"There is no invoice {number}.")
        return invoice

    def with_rules(self, number: str) -> Audit:
        started = time.perf_counter()
        findings = audit_with_rules(self.invoice(number), self.ledger, self.book)
        return Audit(
            invoice_no=number,
            auditor="rules",
            status="completed",
            findings=findings,
            seconds=time.perf_counter() - started,
        )

    def with_agent(self, number: str) -> Audit:
        assert self.model is not None
        return audit_with_agent(
            self.model,
            self.invoice(number),
            self.ledger,
            self.book,
            self._settings.contract_access,
            self._settings.max_steps,
        )

    def audit(self, number: str) -> Audit:
        """What the app does: code for the certain kinds, the agent for the contract."""
        by_rules = self.with_rules(number)
        if self.model is None:
            return by_rules
        audit = self.with_agent(number)
        audit.findings = combine(by_rules.findings, audit.findings)
        audit.auditor = f"rules + {self.model.name}"
        return audit
