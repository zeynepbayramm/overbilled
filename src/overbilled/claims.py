"""What an auditor may say about an invoice.

A claim is an accusation with its evidence. It never contains an amount of money: the model
says what is wrong and where that is written, and code works out what it costs.
"""

from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field


class Kind(StrEnum):
    PRICE = "price"
    DISCOUNT = "discount"
    QUANTITY = "quantity"
    DUPLICATE = "duplicate"
    ARITHMETIC = "arithmetic"


# Models send 640.0 as a float. Through str() it becomes exactly the number they wrote.
Number = Annotated[Decimal, BeforeValidator(lambda v: str(v) if isinstance(v, float) else v)]


class Claim(BaseModel):
    kind: Literal["price", "discount", "quantity", "duplicate", "arithmetic"] = Field(
        description="price: unit price above the agreed one. discount: agreed discount missing or "
        "too low. quantity: more invoiced than delivered. duplicate: order was already invoiced. "
        "arithmetic: the printed totals do not add up."
    )
    line_no: int | None = Field(
        default=None,
        description="The invoice line. Leave out for duplicate, and for a wrong net total.",
    )
    expected_unit_price: Number | None = Field(
        default=None, description="Only for price: the agreed unit price, for example 1250.50"
    )
    expected_discount_percent: Number | None = Field(
        default=None, description="Only for discount: the agreed percentage, for example 8"
    )
    clause: str | None = Field(
        default=None, description="For price and discount: the clause that proves it, as in 4.1"
    )
    other_invoice_no: str | None = Field(
        default=None, description="Only for duplicate: the earlier invoice for the same order"
    )
    reason: str = Field(description="One or two sentences for the person who reviews this")


class Finding(BaseModel):
    """A claim that passed the checks."""

    claim: Claim
    overcharge: Decimal  # before VAT
    evidence: str
