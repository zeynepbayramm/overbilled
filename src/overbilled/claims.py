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


class LineTerms(BaseModel):
    """What the contract says about one invoice line. The agent reads it, code compares it.

    The reasoning comes first on purpose: a model writes the fields in this order, so it
    has to think about dates and conditions before it commits to numbers.
    """

    line_no: int = Field(description="The invoice line")
    reasoning: str = Field(
        description="Short: which price applies on the issue date, whether the contract grants a "
        "percentage for this product, and whether its condition is met"
    )
    agreed_unit_price: Number = Field(
        description="The agreed unit price on the issue date, before any percentage, as 1250.50"
    )
    price_clause: str = Field(description="The clause that prints this price, as 4.1")
    agreed_discount_percent: Number = Field(
        description="The percentage this line must get. 0 if there is none for this product or "
        "its condition is not met"
    )
    discount_clause: str | None = Field(
        default=None, description="The clause that grants the percentage. Leave out if it is 0"
    )


class Finding(BaseModel):
    """A claim that passed the checks."""

    claim: Claim
    overcharge: Decimal  # before VAT
    evidence: str
