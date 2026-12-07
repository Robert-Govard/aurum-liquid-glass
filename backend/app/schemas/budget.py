from decimal import Decimal

from pydantic import BaseModel, Field


# Share of AppSettings.monthly_income, as stored (Numeric 5,2) — of what the
# fixed budgets leave of it (budget_service.percent_base).
Percent = Field(default=None, gt=0, le=100, max_digits=5, decimal_places=2)


class BudgetCreate(BaseModel):
    category_id: int
    # Exactly one of monthly_limit / percent is needed: a fixed amount, or a
    # share of the monthly income that the service turns into the limit
    # (services/budget_service.py). Checked in the service.
    monthly_limit: Decimal | None = Field(default=None, gt=0)
    percent: Decimal | None = Percent
    # Envelope account whose balance fills the bar; None = spending only.
    account_id: int | None = None


class BudgetUpdate(BaseModel):
    # Partial update. percent given = the limit follows the income from now
    # on; monthly_limit given without percent (or percent: null) = a fixed
    # amount again. Neither given = the amount stays as it is.
    monthly_limit: Decimal | None = Field(default=None, gt=0)
    percent: Decimal | None = Percent
    # Left out of the request = keep the current link; null = unlink.
    account_id: int | None = None


class BudgetRead(BaseModel):
    id: int
    category_id: int
    category_name: str
    category_color: str
    category_icon: str | None
    monthly_limit: Decimal
    # Share of the monthly income the limit is derived from; None = fixed.
    percent: Decimal | None = None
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
    # Share of the monthly income this budget's limit is derived from (the
    # name `percent` above is taken by "% of the limit spent"). None = fixed.
    percent_of_income: Decimal | None = None


class BudgetStatusResponse(BaseModel):
    year: int
    month: int
    items: list[BudgetStatus]
    # The income summary above the list: the user's monthly income (None =
    # not set) and the sum of every budget's monthly_limit, so the page can
    # show "distributed X of Y, Z left / Z short".
    monthly_income: Decimal | None = None
    planned_total: Decimal = Decimal("0")
    # Fixed budgets are taken off the income first; percent budgets share
    # the rest (percent_base = income - fixed_total, never below 0; None
    # without an income).
    fixed_total: Decimal = Decimal("0")
    percent_base: Decimal | None = None
