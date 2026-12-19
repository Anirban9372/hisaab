from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

Category = Literal["meals", "travel", "other"]


class Item(BaseModel):
    name: str
    amount: Decimal


class Receipt(BaseModel):
    vendor: str
    category: Category
    items: list[Item]
    taxes: list[Decimal] = []
    printed_total: Decimal


class Transfer(BaseModel):
    from_person: str
    to_person: str
    amount: Decimal


class Claim(BaseModel):
    reimbursable: Decimal
    excess: Decimal
    transfers: list[Transfer]
    gate_failures: list[str]


class PreviewRequest(BaseModel):
    receipts: list[Receipt]
    people: list[str]
    payer: str
    cap_per_head: Decimal
