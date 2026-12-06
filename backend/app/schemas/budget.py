from decimal import Decimal

from pydantic import BaseModel, Field


class BudgetCreate(BaseModel):
    category_id: int
    monthly_limit: Decimal = Field(gt=0)
    # Envelope account whose balance fills the bar; None = spending only.
    account_id: int | None = None


class BudgetUpdate(BaseModel):
    monthly_limit: Decimal = Field(gt=0)
    # Left out of the request = keep the current link; null = unlink.
    account_id: int | None = None


class BudgetRead(BaseModel):
    id: int
    category_id: int
    category_name: str
    category_color: str
    category_icon: str | None
    monthly_limit: Decimal
    account_id: int | None = None
    account_name: str | None = None


class BudgetStatus(BaseModel):
    """One budgeted category's actual spend for a given month, compared
    against its limit."""

    budget_id: int
    category_id: int
    category_name: str
    category_color: str
    category_icon: str | None
    monthly_limit: Decimal
    spent: Decimal
    remaining: Decimal
    # Can exceed 100 — the UI clamps the progress bar fill, not this number,
    # so "spent 150% of budget" is still visible in the raw value.
    percent: float
    is_over_budget: bool
    # Envelope budgets only: the linked account and its balance at the end of
    # the viewed month. The bar fills from this; spent/percent keep their
    # meaning so the over-budget alert works the same way.
    account_id: int | None = None
    account_name: str | None = None
    account_balance: Decimal | None = None


class BudgetStatusResponse(BaseModel):
    year: int
    month: int
    items: list[BudgetStatus]
