"""Income allocation rule sets. A profile is one named way of splitting an
incoming amount (salary, business profit, a windfall…) across the user's
envelope accounts; its rules list those accounts in priority order with
either a monthly plan (PLAN_FILL) or a percentage (PERCENT). Nothing here
moves money by itself — services/allocation_service.py computes a suggested
split from a profile and, on request, posts it as ordinary TRANSFER
transactions (plus GoalContribution rows for rules linked to a goal)."""
from decimal import Decimal

from sqlalchemy import Boolean, Enum, ForeignKey, Integer, Numeric, String
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import AllocationKind
from app.models.mixins import TimestampMixin


class AllocationProfile(Base, TimestampMixin):
    __tablename__ = "allocation_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[AllocationKind] = mapped_column(
        Enum(AllocationKind, name="allocation_kind", native_enum=False, length=10), nullable=False
    )
    # Where whatever is left after every rule is satisfied goes: see
    # AllocationRemainderShare (replaced the single remainder_account_id
    # column — one account at 100% is the old behaviour). No shares means
    # "leave it on the source account" — the preview reports it as
    # unallocated instead of silently picking an account.
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    rules: Mapped[list["AllocationRule"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan", order_by="AllocationRule.sort_order"
    )
    remainder_shares: Mapped[list["AllocationRemainderShare"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan", order_by="AllocationRemainderShare.sort_order"
    )


class AllocationRule(Base):
    """One envelope inside a profile. Exactly one of amount/percent is
    meaningful, depending on the profile's kind — validated in the service,
    not by a DB constraint, so switching a profile's kind is a plain PUT."""

    __tablename__ = "allocation_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("allocation_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    # Optional: money allocated to this envelope is also logged as a
    # contribution to this goal. SET NULL so deleting the goal keeps the rule.
    goal_id: Mapped[int | None] = mapped_column(ForeignKey("goals.id", ondelete="SET NULL"), nullable=True)
    # Monthly plan for PLAN_FILL profiles.
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    # Share of the incoming amount for PERCENT profiles, 0 < percent <= 100.
    percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    # PLAN_FILL only: take the plan from the budget linked to this rule's
    # account (its monthly_limit) instead of `amount`, so the plan follows the
    # budget when the income or the budget's share changes. Falls back to
    # `amount` when the account has no budget.
    amount_from_budget: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa_false()
    )
    # Priority: lower is filled first.
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    profile: Mapped["AllocationProfile"] = relationship(back_populates="rules")
    account: Mapped["Account"] = relationship()
    goal: Mapped["Goal | None"] = relationship()


class AllocationRemainderShare(Base):
    """One account's share of a profile's leftover — what is left after
    every rule got its plan (PLAN_FILL) or percent (PERCENT). A profile's
    shares add up to 100%, checked in the service; e.g. 60% investments /
    40% day-to-day money. Deleting the account drops its share (CASCADE):
    its part then stays on the source account until the profile is fixed."""

    __tablename__ = "allocation_remainder_shares"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("allocation_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    # 0 < percent <= 100.
    percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    # Display order; the last share also takes the rounding leftovers.
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    profile: Mapped["AllocationProfile"] = relationship(back_populates="remainder_shares")
    account: Mapped["Account"] = relationship()
