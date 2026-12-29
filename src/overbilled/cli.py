"""Command line: overbilled audit | eval | check"""

import argparse
import sys
from pathlib import Path

from overbilled import agent
from overbilled.agent import Audit
from overbilled.config import Settings
from overbilled.evaluate import fingerprint, load_cases, report, run, score
from overbilled.model import LiteLLMModel, ModelError
from overbilled.service import Auditor
from overbilled.world import ensure_world


def main(arguments: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # older Windows consoles cannot print "ş"
    parser = argparse.ArgumentParser(prog="overbilled", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    audit = commands.add_parser("audit", help="audit one invoice and show every step")
    audit.add_argument("invoice_no")
    audit.add_argument("--rules", action="store_true", help="fixed rules only, no model")

    evaluate = commands.add_parser("eval", help="score an auditor on labelled invoices")
    evaluate.add_argument("--split", choices=["dev", "test"], default="dev")
    evaluate.add_argument("--rules", action="store_true", help="fixed rules only, no model")
    evaluate.add_argument("--attack", action="store_true", help="add manipulative invoice notes")
    evaluate.add_argument("--quick", action="store_true", help="one invoice of every kind")
    evaluate.add_argument("--out", type=Path, help="write the report to this Markdown file")
    evaluate.add_argument(
        "--min-found", type=float, metavar="SHARE", help="fail if fewer errors are found"
    )

    commands.add_parser("check", help="test whether the model answers and can call tools")

    options = parser.parse_args(arguments)
    settings = Settings()
    try:
        if options.command == "audit":
            return _audit(options, settings)
        if options.command == "eval":
            return _evaluate(options, settings)
        return _check(settings)
    except (KeyError, ModelError) as error:
        print(error.args[0], file=sys.stderr)
        return 1


def _audit(options: argparse.Namespace, settings: Settings) -> int:
    model = None if options.rules else LiteLLMModel(settings)
    auditor = Auditor(ensure_world(settings.data_path, "dev"), settings, model)
    audit = auditor.audit(options.invoice_no)
    for step in audit.steps:
        if step.said:
            print(f"The model says: {step.said}\n")
        if step.tool:
            print(f"> {step.tool} {step.arguments}\n{step.result}\n")
    print(f"{audit.invoice_no}: {audit.status}, {len(audit.findings)} finding(s)")
    if audit.unread_lines:
        print(f"Lines without a check of the price: {audit.unread_lines}")
    if audit.error:
        print(audit.error)
    for finding in audit.findings:
        print(f"- {finding.claim.kind}: {finding.overcharge} TL. {finding.claim.reason}")
        print(f"  {finding.evidence}")
    return 0 if audit.status == "completed" else 1


def _evaluate(options: argparse.Namespace, settings: Settings) -> int:
    split = f"{options.split}-attack" if options.attack else options.split
    world = ensure_world(settings.data_path, split)
    cases = load_cases(world)
    if options.quick:
        cases = list({case.case: case for case in reversed(cases)}.values())[::-1]
    model = None if options.rules else LiteLLMModel(settings)
    auditor = Auditor(world, settings, model)
    by_rules = {c.invoice_no: auditor.with_rules(c.invoice_no).findings for c in cases}
    scores = {"Rules": score(cases, by_rules)}
    audits: list[Audit] | None = None
    title = f"Rules, {split} set"

    if model:
        setup = fingerprint(
            agent.VERSION,
            agent._SYSTEM,
            agent._tools(settings.contract_access),
            settings.model_dump(mode="json", exclude={"data_path", "ollama_base_url"}),
        )
        log = settings.data_path / "runs" / f"{split}-{setup}.jsonl"

        def progress(position: int, total: int, audit: Audit) -> None:
            kinds = ", ".join(f.claim.kind for f in audit.findings) or "nothing found"
            state = "" if audit.status == "completed" else f" ({audit.status})"
            print(f"[{position}/{total}] {audit.invoice_no} {audit.seconds:.0f} s: {kinds}{state}")
            if audit.status == "failed":
                # Going on would only repeat the failure. Finished audits are in the log.
                raise ModelError(f"{audit.error}\nRun the same command again to continue.")

        by_number = run(cases, auditor.audit, log, progress)
        audits = list(by_number.values())
        found = {number: audit.findings for number, audit in by_number.items()}
        incomplete = {audit.invoice_no for audit in audits if audit.status != "completed"}
        scores["Rules + agent"] = score(cases, found, incomplete)
        title = f"{settings.model}, contract access: {settings.contract_access}, {split} set"

    text = report(title, scores, audits)
    print(f"\n{text}")
    if options.out:
        options.out.parent.mkdir(parents=True, exist_ok=True)
        options.out.write_text(text, encoding="utf-8")
    judged = list(scores.values())[-1]
    if options.min_found is not None and judged.recall < options.min_found:
        print(f"Only {judged.recall:.0%} of the errors were found.", file=sys.stderr)
        return 1
    return 0


def _check(settings: Settings) -> int:
    model = LiteLLMModel(settings)
    tool = {
        "type": "function",
        "function": {
            "name": "run_sql",
            "description": "Run a SELECT statement",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    }
    question = "How many rows does the table invoices have? Use the tool."
    reply = model.reply([{"role": "user", "content": question}], [tool])
    if not reply.tool_calls:
        print(f"{model.name} answers, but did not call the tool: {reply.text[:200]}")
        return 1
    print(f"{model.name} works. It called {reply.tool_calls[0].name}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
