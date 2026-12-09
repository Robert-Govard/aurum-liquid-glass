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


class AllocationRemainderShareInput(BaseModel):
    account_id: int
    percent: Decimal = Field(gt=0, le=100, max_digits=5, decimal_places=2)


class AllocationProfileInput(BaseModel):
    """Create or fully replace a profile. Rule priority is the order of
    `rules` — the first rule is filled first."""

    name: str = Field(min_length=1, max_length=100)
    kind: AllocationKind
    # Legacy shortcut for one remainder account at 100% — used only when
    # remainder_shares is empty.
    remainder_account_id: int | None = None
    rules: list[AllocationRuleInput] = Field(default_factory=list)
    # How the leftover is split; percents must add up to exactly 100.
    # Empty (and no remainder_account_id) = the leftover stays on the source.
    remainder_shares: list[AllocationRemainderShareInput] = Field(default_factory=list)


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


class AllocationRemainderShareRead(BaseModel):
    account_id: int
    account_name: str
    percent: Decimal


class AllocationProfileRead(BaseModel):
    id: int
    name: str
    kind: AllocationKind
    # The account of a single 100% share (the old one-account remainder);
    # None when there are no shares or several.
    remainder_account_id: int | None
    sort_order: int
    rules: list[AllocationRuleRead]
    remainder_shares: list[AllocationRemainderShareRead] = Field(default_factory=list)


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
    # PLAN_FILL, account with a linked budget only (else None) — the same
    # numbers as that budget's bar on the budget page: spent in the budget's
    # category this month (any account) and the account's balance at the end
    # of the month.
    spent: Decimal | None = None
    balance: Decimal | None = None
    # What counts toward the plan: spent + balance for a budget-linked
    # account, the net transfers (`already`) for any other line.
    covered: Decimal = Decimal("0")
    # Total suggested for this line, `surplus` included.
    suggested: Decimal
    # The part of `suggested` that is this account's share of the leftover.
    surplus: Decimal = Decimal("0")
    # PLAN_FILL: `planned` came from the account's budget, not the rule.
    planned_from_budget: bool = False
    # The account was archived after the profile was saved: it gets nothing
    # (its share flows on to the next rules / the remainder) until the rule
    # is changed.
    account_archived: bool


class AllocationRemainderLine(BaseModel):
    """One share of the leftover. `in_rules`: the account is also one of the
    profile's rules — its amount is then already inside that line's
    `suggested` (as `surplus`) and the page shows no separate row for it."""

    account_id: int
    account_name: str
    percent: Decimal
    amount: Decimal
    in_rules: bool


class AllocationPreviewResponse(BaseModel):
    profile_id: int
    kind: AllocationKind
    amount: Decimal
    lines: list[AllocationPreviewLine]
    # The leftover after every rule, as split by the profile's shares.
    remainder_lines: list[AllocationRemainderLine] = Field(default_factory=list)
    # Sum of the remainder lines that are not rules (they get rows of their
    # own) — what used to go to the single remainder account.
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
