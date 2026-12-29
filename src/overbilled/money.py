"""Amounts are Decimal everywhere. Floats exist only inside the SQL database."""

import re
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def exact(value: float | int | str) -> Decimal:
    """A database value as Decimal. str() gives back the two decimals that were stored."""
    return Decimal(str(value))


def format_amount(value: Decimal, language: str) -> str:
    text = f"{cents(value):,.2f}"
    return text.translate(str.maketrans(",.", ".,")) if language == "tr" else text


def numbers_in(text: str, language: str) -> set[Decimal]:
    """Every number printed in the text, read by the rules of its language.

    The language matters: 1.250 is one thousand two hundred fifty in a Turkish contract
    and one and a quarter in an English one.
    """
    thousands, decimal = (".", ",") if language == "tr" else (",", ".")
    found = set()
    for token in _NUMBER.findall(text):
        plain = token.replace(thousands, "").replace(decimal, ".")
        if plain.count(".") <= 1:
            found.add(Decimal(plain))
    return found
