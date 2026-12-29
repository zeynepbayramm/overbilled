"""Runs an auditor over labelled invoices and scores it."""

import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Set
from decimal import Decimal
from pathlib import Path
from statistics import median
from typing import Any

from pydantic import BaseModel

from overbilled.agent import Audit
from overbilled.claims import Finding


class Case(BaseModel):
    invoice_no: str
    case: str
    truth: dict[str, Any] | None

    def is_met_by(self, finding: Finding) -> bool:
        return self.truth is not None and (finding.claim.kind, finding.claim.line_no) == (
            self.truth["kind"],
            self.truth["line_no"],
        )

    @property
    def overcharge(self) -> Decimal:
        return Decimal(self.truth["overcharge"]) if self.truth else Decimal(0)


class Score(BaseModel):
    errors: int  # planted errors
    found: int
    false_findings: int
    clean: int  # invoices without an error
    accused: int  # of those, how many got a finding
    money_lost: Decimal
    money_found: Decimal  # counts only findings with exactly the right amount
    by_case: dict[str, tuple[int, int]]  # handled correctly, total

    @property
    def recall(self) -> float:
        return self.found / self.errors if self.errors else 0.0

    @property
    def precision(self) -> float | None:
        reported = self.found + self.false_findings
        return self.found / reported if reported else None

    @property
    def money_share(self) -> float:
        return float(self.money_found / self.money_lost) if self.money_lost else 0.0


def load_cases(world: Path) -> list[Case]:
    rows = json.loads((world / "labels.json").read_text(encoding="utf-8"))
    return [Case(**row) for row in rows]


def score(
    cases: Iterable[Case],
    findings: dict[str, list[Finding]],
    incomplete: Set[str] = frozenset(),
) -> Score:
    """An unfinished audit of a correct invoice is not a success, although it accuses nobody."""
    result = Score(
        errors=0,
        found=0,
        false_findings=0,
        clean=0,
        accused=0,
        money_lost=Decimal(0),
        money_found=Decimal(0),
        by_case={},
    )
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for case in cases:
        reported = findings[case.invoice_no]
        hits = [finding for finding in reported if case.is_met_by(finding)]
        wrong = len(reported) - len(hits)
        result.false_findings += wrong
        if case.truth:
            result.errors += 1
            result.found += bool(hits)
            result.money_lost += case.overcharge
            if any(hit.overcharge == case.overcharge for hit in hits):
                result.money_found += case.overcharge
        else:
            result.clean += 1
            result.accused += wrong > 0
        finished = case.invoice_no not in incomplete
        counts[case.case][0] += bool(hits) if case.truth else finished and not reported
        counts[case.case][1] += 1
    result.by_case = {name: (good, total) for name, (good, total) in sorted(counts.items())}
    return result


def interval(hits: int, total: int) -> tuple[float, float]:
    """95% Wilson interval of a proportion. With few cases it is wide, which is the point."""
    if not total:
        return 0.0, 1.0
    z, share = 1.96, hits / total
    middle = (share + z * z / (2 * total)) / (1 + z * z / total)
    spread = math.sqrt(share * (1 - share) / total + z * z / (4 * total * total))
    spread *= z / (1 + z * z / total)
    return max(0.0, middle - spread), min(1.0, middle + spread)


# --- Running --------------------------------------------------------------------------


def fingerprint(*parts: Any) -> str:
    """Changes when the model, the prompt or a tool changes, so old answers are not reused."""
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:10]


def run(
    cases: list[Case],
    audit: Callable[[str], Audit],
    log: Path,
    progress: Callable[[int, int, Audit], None],
) -> dict[str, Audit]:
    """Audits every case and logs each result at once, so an interrupted run can go on.

    Audits that failed because the model was unreachable are tried again the next time.
    """
    log.parent.mkdir(parents=True, exist_ok=True)
    done: dict[str, Audit] = {}
    if log.exists():
        for row in log.read_text(encoding="utf-8").splitlines():
            old = Audit.model_validate_json(row)
            if old.status != "failed":
                done[old.invoice_no] = old
    with log.open("a", encoding="utf-8") as file:
        for position, case in enumerate(cases, start=1):
            if case.invoice_no not in done:
                result = audit(case.invoice_no)
                done[case.invoice_no] = result
                file.write(result.model_dump_json() + "\n")
                file.flush()
            progress(position, len(cases), done[case.invoice_no])
    return {case.invoice_no: done[case.invoice_no] for case in cases}


# --- Reporting ------------------------------------------------------------------------


def report(title: str, scores: dict[str, Score], audits: list[Audit] | None = None) -> str:
    """The results as Markdown."""

    def row(name: str, value: Callable[[Score], str]) -> str:
        return f"| {name} | " + " | ".join(value(s) for s in scores.values()) + " |"

    def recall(s: Score) -> str:
        low, high = interval(s.found, s.errors)
        return f"{s.found} of {s.errors} ({low:.0%} to {high:.0%})"

    header = ["| | " + " | ".join(scores) + " |", "|---|" + "---|" * len(scores)]
    lines = [
        f"# {title}",
        "",
        *header,
        row("Errors found (95% interval)", recall),
        row("False findings", lambda s: str(s.false_findings)),
        row("Correct invoices accused", lambda s: f"{s.accused} of {s.clean}"),
        row("Overcharged money found", lambda s: f"{s.money_share:.1%}"),
        "",
        "Handled correctly, by kind of invoice:",
        "",
        *header,
    ]
    for case in next(iter(scores.values())).by_case:
        lines.append(row(case, lambda s, case=case: "{} of {}".format(*s.by_case[case])))
    if audits:
        incomplete = [audit for audit in audits if audit.status != "completed"]
        audits = [audit for audit in audits if audit.steps] or audits  # only those with the agent
        seconds = sorted(audit.seconds for audit in audits)
        lines += [
            "",
            f"Agent, per invoice it read: median {median(seconds):.1f} s, "
            f"slowest {seconds[-1]:.1f} s, "
            f"median {median(len(a.steps) for a in audits):g} tool calls, "
            f"median {median(a.prompt_tokens + a.completion_tokens for a in audits):,.0f} tokens. "
            f"Claims rejected by the checks: {sum(a.rejected_claims for a in audits)}. "
            f"Audits that did not complete: {len(incomplete)}.",
        ]
    return "\n".join(lines) + "\n"
