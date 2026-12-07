from datetime import date as date_
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

# manual: the user sets the percents. no_cushion / has_cushion: fixed
# presets. goal: shares derived from a goal on the cushion's account.
SavingsMode = Literal["manual", "no_cushion", "has_cushion", "goal"]


class SavingsShares(BaseModel):
    """Whole percents of what the fixed budgets leave; they add up to 100."""

    business: int
    cushion: int
    life: int


class SavingsPlanUpdate(BaseModel):
    """The whole plan, replaced at once (PUT). Roles may be left out in the
    manual mode; every other mode needs all three, and the goal mode also a
    goal_amount and a cushion budget with an envelope account."""

    mode: SavingsMode
    business_budget_id: int | None = None
    cushion_budget_id: int | None = None
    life_budget_id: int | None = None
    goal_amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    goal_date: date_ | None = None


class SavingsPlanRead(BaseModel):
    mode: SavingsMode
    business_budget_id: int | None
    cushion_budget_id: int | None
    life_budget_id: int | None
    goal_amount: Decimal | None
    goal_date: date_ | None
    # The shares the plan sets right now; null in the manual mode, or while
    # a role or the income is missing (the plan is then idle).
    shares: SavingsShares | None = None
    # Balance of the cushion budget's envelope account; null without one.
    saved: Decimal | None = None
    # Goal with a date: what the cushion needs a month to make the deadline.
    monthly_to_cushion: Decimal | None = None
