"""Contract clauses and a keyword search over them."""

import json
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

_STEM = 5


@dataclass(frozen=True)
class Clause:
    supplier_id: str
    document: str
    clause: str
    language: str
    text: str


def fold(text: str) -> str:
    """Lower case without accents, by Turkish rules: İ, I, ı and i all become i."""
    text = text.replace("İ", "i").replace("I", "i").lower().replace("ı", "i")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def terms(text: str) -> list[str]:
    """Search terms: lower case, without accents, cut to five letters.

    Turkish puts endings on words (fatura, faturalar, faturanın). Keeping the first five
    letters is a simple stemmer that works well for it and does little harm in English.
    """
    # "80GR" and "80 g" should share the number.
    return [token[:_STEM] for token in re.findall(r"[a-z]+|\d+", fold(text))]


class ContractBook:
    def __init__(self, clauses: list[Clause]) -> None:
        self._clauses = clauses

    @classmethod
    def load(cls, path: Path) -> "ContractBook":
        return cls([Clause(**row) for row in json.loads(path.read_text(encoding="utf-8"))])

    def of(self, supplier_id: str) -> list[Clause]:
        return [clause for clause in self._clauses if clause.supplier_id == supplier_id]

    def find(self, supplier_id: str, number: str) -> Clause | None:
        return next((c for c in self.of(supplier_id) if c.clause == number), None)

    def search(self, supplier_id: str, query: str, count: int = 4) -> list[Clause]:
        """BM25 over the clauses of one supplier. Other suppliers' prices are out of reach."""
        clauses = self.of(supplier_id)
        bags = [Counter(terms(f"{c.document} {c.text}")) for c in clauses]
        if not bags:
            return []
        average = sum(bag.total() for bag in bags) / len(bags)
        scores = [0.0] * len(bags)
        for term in set(terms(query)):
            containing = sum(term in bag for bag in bags)
            weight = math.log(1 + (len(bags) - containing + 0.5) / (containing + 0.5))
            for position, bag in enumerate(bags):
                frequency = bag[term]
                length = 0.25 + 0.75 * bag.total() / average
                scores[position] += weight * frequency * 2.2 / (frequency + 1.2 * length)
        ranked = sorted(range(len(bags)), key=lambda i: -scores[i])
        return [clauses[i] for i in ranked[:count] if scores[i] > 0]
