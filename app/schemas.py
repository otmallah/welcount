from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.accounts import TransactionType

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class TransactionIn(BaseModel):
    # Amounts are integer cents (money in > 0, money out < 0): no float rounding.
    amount_cents: int = Field(strict=True)
    label: Text
    reference: Text
    type: TransactionType

    @model_validator(mode="after")
    def check_amount(self) -> "TransactionIn":
        if self.amount_cents == 0:
            raise ValueError("amount_cents must not be zero")
        if self.type != TransactionType.TRANSFER and self.amount_cents > 0:
            raise ValueError("a card payment is money out: amount_cents must be negative")
        return self


class TransactionOut(BaseModel):
    id: int
    amount_cents: int
    label: str
    reference: str
    type: TransactionType
    received_at: datetime


class AccountOut(BaseModel):
    currency: str
    balance_cents: int
    available_cents: int
    transactions: list[TransactionOut]
