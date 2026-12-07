"""A monthly spending limit for one expense category — compared against
actual spend for whichever month is being viewed (services/budget_service.py).
Not month-scoped itself: one limit per category, in effect until changed.
An optional account link turns it into an envelope: the page then fills the
bar from that account's balance (money set aside), not only from spending."""
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin


class Budget(Base, TimestampMixin):
    __tablename__ = "budgets"

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    monthly_limit: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    # Share of the user's monthly income (AppSettings.monthly_income), 0–100.
    # When set, monthly_limit is derived from it by the service and kept in
    # sync whenever the income changes — everything else keeps reading
    # monthly_limit. NULL = a fixed amount.
    percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # Envelope account. SET NULL on delete: losing the account must not take
    # the user's budget with it.
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)

    category: Mapped["Category"] = relationship()
    account: Mapped["Account"] = relationship()
