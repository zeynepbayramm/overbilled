"""Audits and the decisions people made about them.

Kept apart from the ledger: the agent can query the ledger, and it should see neither its
earlier verdicts nor what reviewers thought of them.
"""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from overbilled.agent import Audit

Decision = Literal["approved", "rejected"]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS audits (
    id INTEGER PRIMARY KEY, invoice_no TEXT NOT NULL, created_at TEXT NOT NULL, audit TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    audit_id INTEGER NOT NULL REFERENCES audits, finding INTEGER NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected')),
    decided_at TEXT NOT NULL, PRIMARY KEY (audit_id, finding)
);
"""


class AuditStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        with closing(self._connect()) as connection:
            connection.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path)

    def save(self, audit: Audit) -> int:
        with closing(self._connect()) as connection, connection:
            cursor = connection.execute(
                "INSERT INTO audits (invoice_no, created_at, audit) VALUES (?, ?, ?)",
                (audit.invoice_no, _now(), audit.model_dump_json()),
            )
            return cursor.lastrowid

    def latest(self) -> dict[str, tuple[int, Audit]]:
        """The newest audit of every invoice, as {invoice_no: (id, audit)}."""
        with closing(self._connect()) as connection:
            rows = connection.execute("SELECT id, invoice_no, audit FROM audits ORDER BY id")
            return {number: (id_, Audit.model_validate_json(text)) for id_, number, text in rows}

    def decide(self, audit_id: int, finding: int, decision: Decision) -> None:
        with closing(self._connect()) as connection, connection:
            connection.execute(
                "INSERT OR REPLACE INTO decisions VALUES (?, ?, ?, ?)",
                (audit_id, finding, decision, _now()),
            )

    def decisions(self, audit_id: int) -> dict[int, Decision]:
        with closing(self._connect()) as connection:
            return dict(
                connection.execute(
                    "SELECT finding, decision FROM decisions WHERE audit_id = ?", (audit_id,)
                ).fetchall()
            )


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
