"""The user's savings mode: which budgets play business, cushion and life,
and how their shares of the income are set — by hand (manual), by a preset,
or toward a goal measured against the cushion budget's envelope account.
One row per user; services/savings_plan_service.py turns it into percents."""
from datetime import date as date_
from decimal import Decimal

from sqlalchemy import Date, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import TimestampMixin


class SavingsPlan(Base, TimestampMixin):
    __tablename__ = "savings_plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    # manual | no_cushion | has_cushion | goal — see SavingsMode.
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")
    # Role budgets. SET NULL on delete: losing a budget leaves the plan idle
    # until a role is picked again, never takes the plan with it.
    business_budget_id: Mapped[int | None] = mapped_column(
        ForeignKey("budgets.id", ondelete="SET NULL"), nullable=True
    )
    cushion_budget_id: Mapped[int | None] = mapped_column(
        ForeignKey("budgets.id", ondelete="SET NULL"), nullable=True
    )
    life_budget_id: Mapped[int | None] = mapped_column(ForeignKey("budgets.id", ondelete="SET NULL"), nullable=True)
    # Goal mode: the amount to have on the cushion's envelope account, and an
    # optional deadline (then the share is what the deadline needs).
    goal_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    goal_date: Mapped[date_ | None] = mapped_column(Date, nullable=True)
