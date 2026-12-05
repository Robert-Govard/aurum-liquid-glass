"""Request/response shapes for income allocation (see
services/allocation_service.py for the rules behind them)."""
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.enums import AllocationKind


class AllocationRuleInput(BaseModel):
    account_id: int
    goal_id: int | None = None
    # Which of amount/percent is required depends on the profile's kind —
    # checked in the service, where the kind is known.
    amount: Decimal | None = None
    percent: Decimal | None = None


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


class AllocationProfileRead(BaseModel):
    id: int
    name: str
    kind: AllocationKind
    remainder_account_id: int | None
    sort_order: int
    rules: list[AllocationRuleRead]
