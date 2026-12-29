"""Read-only access to invoices and deliveries, for code and for the agent's own SQL."""

import re
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from overbilled.contracts import fold
from overbilled.money import cents, exact

MAX_ROWS = 40
MAX_SECONDS = 2.0

# What a query may do. Everything else, such as INSERT, ATTACH or PRAGMA, is refused by SQLite
# itself while it compiles the statement, so no text pattern has to recognise bad SQL.
_ALLOWED = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
    sqlite3.SQLITE_RECURSIVE,
}


class QueryError(ValueError):
    """The query was refused or failed. The message is written for the agent."""


@dataclass(frozen=True)
class Line:
    line_no: int
    description: str
    unit: str
    quantity: int
    unit_price: Decimal
    discount_percent: Decimal
    line_total: Decimal

    def total_at(
        self,
        quantity: int | None = None,
        unit_price: Decimal | None = None,
        discount_percent: Decimal | None = None,
    ) -> Decimal:
        """What the line would cost if some of its values were different."""
        quantity = self.quantity if quantity is None else quantity
        price = self.unit_price if unit_price is None else unit_price
        discount = self.discount_percent if discount_percent is None else discount_percent
        return cents(quantity * price * (100 - discount) / 100)


@dataclass(frozen=True)
class Invoice:
    invoice_no: str
    supplier_id: str
    supplier: str
    order_no: str
    issue_date: str
    net_total: Decimal
    vat_total: Decimal
    gross_total: Decimal
    note: str
    lines: tuple[Line, ...]

    def line(self, number: int | None) -> Line | None:
        return next((line for line in self.lines if line.line_no == number), None)


class Ledger:
    def __init__(self, path: Path) -> None:
        self._uri = f"{path.resolve().as_uri()}?mode=ro"

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._uri, uri=True)

    def _rows(self, sql: str, *values: Any) -> list[sqlite3.Row]:
        with closing(self._connect()) as connection:
            connection.row_factory = sqlite3.Row
            return connection.execute(sql, values).fetchall()

    def invoice_numbers(self) -> list[str]:
        return [row[0] for row in self._rows("SELECT invoice_no FROM invoices ORDER BY 1")]

    def invoice(self, number: str) -> Invoice | None:
        rows = self._rows(
            "SELECT i.*, s.name AS supplier FROM invoices i JOIN suppliers s USING (supplier_id) "
            "WHERE invoice_no = ?",
            number,
        )
        if not rows:
            return None
        head = dict(rows[0])
        for column in ("net_total", "vat_total", "gross_total"):
            head[column] = exact(head[column])
        lines = self._rows(
            "SELECT line_no, description, unit, quantity, unit_price, discount_percent, line_total "
            "FROM invoice_lines WHERE invoice_no = ? ORDER BY line_no",
            number,
        )
        return Invoice(
            **head,
            lines=tuple(
                Line(*row[:4], *(exact(value) for value in (row[4], row[5], row[6])))
                for row in lines
            ),
        )

    def invoices_for_order(self, supplier_id: str, order_no: str) -> list[str]:
        """Invoice numbers, oldest first."""
        rows = self._rows(
            "SELECT invoice_no FROM invoices WHERE supplier_id = ? AND order_no = ? "
            "ORDER BY issue_date, invoice_no",
            supplier_id,
            order_no,
        )
        return [row[0] for row in rows]

    def delivered(self, supplier_id: str, order_no: str, description: str) -> int:
        rows = self._rows(
            "SELECT COALESCE(SUM(quantity), 0) FROM deliveries "
            "WHERE supplier_id = ? AND order_no = ? AND description = ?",
            supplier_id,
            order_no,
            description,
        )
        return rows[0][0]

    def query(self, sql: str, invoice: Invoice) -> str:
        """Runs SQL written by a model and returns a small text table.

        The query works on a copy of the tables in HISTORY: only this supplier, and only what
        was known when the invoice arrived. Sums over earlier invoices are then right even
        if the model forgets a condition.
        """
        with closing(sqlite3.connect("file::memory:", uri=True)) as connection:
            connection.execute("ATTACH DATABASE ? AS ledger", (self._uri,))
            for name, content in _history_of(invoice).items():
                connection.execute(f"CREATE TABLE {name} AS {content}")
            connection.commit()
            # From here on the real ledger is out of reach, whatever the query looks like.
            connection.execute("DETACH DATABASE ledger")
            connection.create_function("like", 2, _like, deterministic=True)
            connection.set_authorizer(_authorize)
            deadline = time.monotonic() + MAX_SECONDS
            connection.set_progress_handler(lambda: time.monotonic() > deadline, 1000)
            try:
                cursor = connection.execute(sql)
                rows = cursor.fetchmany(MAX_ROWS + 1)
            except (sqlite3.Error, sqlite3.Warning) as error:
                raise QueryError(_explain(error)) from error
        if cursor.description is None:
            raise QueryError("Only SELECT statements are allowed.")
        table = [" | ".join(column[0] for column in cursor.description)]
        table += [
            " | ".join("NULL" if v is None else str(v) for v in row) for row in rows[:MAX_ROWS]
        ]
        if not rows:
            table.append("(no rows)")
        if len(rows) > MAX_ROWS:
            table.append(f"(only the first {MAX_ROWS} rows; use SUM, COUNT or a WHERE condition)")
        return "\n".join(table)


# What the agent is told about the tables that its SQL can use.
HISTORY = """\
earlier_lines(invoice_no, issue_date, description, unit, quantity)"""


def _history_of(invoice: Invoice) -> dict[str, str]:
    supplier, number, day = (
        "'" + value.replace("'", "''") + "'"
        for value in (invoice.supplier_id, invoice.invoice_no, invoice.issue_date)
    )
    earlier = f"i.supplier_id = {supplier} AND i.invoice_no <> {number} AND i.issue_date <= {day}"
    return {
        "earlier_lines": "SELECT i.invoice_no, i.issue_date, l.description, l.unit, l.quantity "
        "FROM ledger.invoice_lines l JOIN ledger.invoices i ON i.invoice_no = l.invoice_no "
        f"WHERE {earlier}",
    }


def _like(pattern: str | None, value: Any) -> bool | None:
    """LIKE that knows Turkish. SQLite's own finds "streç film" but not "STREÇ FİLM"."""
    if pattern is None or value is None:
        return None
    parts = (re.escape(c) if c not in "%_" else {"%": ".*", "_": "."}[c] for c in fold(pattern))
    return re.fullmatch("".join(parts), fold(str(value)), re.DOTALL) is not None


def _authorize(action: int, first: str | None, second: str | None, *_: Any) -> int:
    if action not in _ALLOWED or "load_extension" in (first, second):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def _explain(error: Exception) -> str:
    text = str(error)
    if re.search(r"not authorized|prohibited", text):
        return "Refused: only SELECT on earlier_lines is allowed."
    if "interrupted" in text:
        return f"Stopped after {MAX_SECONDS:g} seconds. Write a simpler query."
    return f"SQL error: {text}"
