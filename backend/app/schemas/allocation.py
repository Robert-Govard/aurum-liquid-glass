"""Request/response shapes for income allocation (see
services/allocation_service.py for the rules behind them)."""
from datetime import date as date_
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.enums import AllocationKind


class AllocationRuleInput(BaseModel):
    account_id: int
    goal_id: int | None = None
    # Which of amount/percent is required depends on the profile's kind —
    # checked in the service, where the kind is known. Precision matches the
    # columns (Numeric 14,2 / 5,2), so what's validated is what gets stored.
    amount: Decimal | None = Field(default=None, max_digits=14, decimal_places=2)
    percent: Decimal | None = Field(default=None, max_digits=5, decimal_places=2)
    # PLAN_FILL only: the plan is the budget of this account (its
    # monthly_limit); `amount` is then optional and used only as a fallback
    # when the account has no budget.
    amount_from_budget: bool = False


class AllocationProfileInput(BaseModel):
    """Create or fully replace a profile. Rule priority is the order of
    `rules` — the first rule is filled first."""

    name: str = Field(min_length=1, max_length=100)
    kind: AllocationKind
    remainder_account_id: int | None = None
    rules: list[AllocationRuleInput] = Field(default_factory=list)


class AllocationRuleRead(BaseModel):
    id: int
    account_id: int
    account_name: str
    goal_id: int | None
    goal_name: str | None
    amount: Decimal | None
    percent: Decimal | None
    sort_order: int
    amount_from_budget: bool = False


class AllocationProfileRead(BaseModel):
    id: int
    name: str
    kind: AllocationKind
    remainder_account_id: int | None
    sort_order: int
    rules: list[AllocationRuleRead]


class AllocationPreviewRequest(BaseModel):
    profile_id: int
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    # Month whose transfers count as "already allocated" for PLAN_FILL —
    # defaults to the current month.
    year: int | None = Field(default=None, ge=2000, le=2100)
    month: int | None = Field(default=None, ge=1, le=12)


class AllocationPreviewLine(BaseModel):
    account_id: int
    account_name: str
    goal_id: int | None
    # Monthly plan (PLAN_FILL) or share (PERCENT); the other one is None.
    planned: Decimal | None
    percent: Decimal | None
    # Net transfers into the account during the month (in minus out).
    already: Decimal
    # PLAN_FILL, envelope with a fixed budget only: expenses already paid in
    # that budget's category this month (from any account). None otherwise.
    paid: Decimal | None = None
    # What counts toward the plan: `already`, or `paid` when that is larger
    # (fixed budgets only). Equals `already` for every other line.
    covered: Decimal = Decimal("0")
    suggested: Decimal
    # PLAN_FILL: `planned` came from the account's budget, not the rule.
    planned_from_budget: bool = False
    # The account was archived after the profile was saved: it gets nothing
    # (its share flows on to the next rules / the remainder) until the rule
    # is changed.
    account_archived: bool


class AllocationPreviewResponse(BaseModel):
    profile_id: int
    kind: AllocationKind
    amount: Decimal
    lines: list[AllocationPreviewLine]
    remainder_account_id: int | None
    remainder_account_name: str | None
    # Goes to remainder_account_id. Zero when the remainder account is also
    # one of the rules — the leftover is folded into that line instead.
    remainder: Decimal
    # Left on the source account: no remainder account configured.
    unallocated: Decimal


class AllocationApplyLine(BaseModel):
    account_id: int
    # Same precision as Transaction.amount: a sub-cent value would otherwise
    # be stored as a 0.00 transfer.
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    goal_id: int | None = None


class AllocationApplyRequest(BaseModel):
    source_account_id: int
    date: date_
    # Prefix for each transfer's description and the goal contribution's
    # note — the client sends it in the user's language.
    note: str | None = Field(default=None, max_length=200)
    lines: list[AllocationApplyLine] = Field(min_length=1)


class AllocationApplyResult(BaseModel):
    transfers_created: int
    contributions_created: int
