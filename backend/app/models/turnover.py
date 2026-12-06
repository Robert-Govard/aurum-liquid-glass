"""«Оборот» — bookkeeping for reselling goods: a product catalog, purchased
units (one row = one unit, as in the spreadsheet it replaces), their sales,
and per-user settings. Money is not stored here: a paid purchase, a refund
and a sale each own ordinary Transaction rows on the user's business
account, created and kept in sync by services/turnover_service.py and
marked with Transaction.turnover_source. Statistics are derived on the fly
(services/turnover_stats_service.py). Photos of a unit live in
turnover_purchase_photos (services/turnover_photo_service.py)."""
from datetime import date as date_
from decimal import Decimal

from sqlalchemy import Boolean, Date, Enum, ForeignKey, Integer, LargeBinary, Numeric, String, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import PurchaseStatus, SaleStatus
from app.models.mixins import TimestampMixin


class TurnoverSettings(Base, TimestampMixin):
    """One row per user, created with defaults on first read."""

    __tablename__ = "turnover_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    # The account purchases are paid from and sales are paid into. NULL means
    # purchases/sales are recorded without moving money.
    business_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True
    )
    start_date: Mapped[date_ | None] = mapped_column(Date, nullable=True)
    capital_goal: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("100000"))
    # Which allocation profile splits the month's net profit (overview only).
    profit_profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("allocation_profiles.id", ondelete="SET NULL"), nullable=True
    )
    # Categories the generated transactions use — created per user on first
    # settings save, stored by id so the user can rename them freely.
    purchase_category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    sale_category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    sale_costs_category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    refund_category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    # Forecast parameters (per-unit averages and the monthly top-up).
    forecast_unit_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    forecast_sale_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    forecast_sale_costs: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    forecast_delay_months: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    forecast_monthly_topup: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))


class TurnoverProduct(Base, TimestampMixin):
    __tablename__ = "turnover_products"
    __table_args__ = (UniqueConstraint("user_id", "code_prefix", name="uq_turnover_products_user_prefix"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    # Unit codes are "<prefix>-<NNN>", e.g. ABC-001.
    code_prefix: Mapped[str] = mapped_column(String(20), nullable=False)
    planned_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    planned_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    # Clothing units have a size; the unit card shows it only for these.
    is_clothing: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())


class TurnoverPurchase(Base, TimestampMixin):
    """One purchased unit — also its stock record."""

    __tablename__ = "turnover_purchases"
    __table_args__ = (UniqueConstraint("user_id", "unit_code", name="uq_turnover_purchases_user_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("turnover_products.id", ondelete="RESTRICT"), nullable=False)
    unit_code: Mapped[str] = mapped_column(String(40), nullable=False)
    seller: Mapped[str | None] = mapped_column(String(150), nullable=True)
    ordered_date: Mapped[date_ | None] = mapped_column(Date, nullable=True)
    paid_date: Mapped[date_ | None] = mapped_column(Date, nullable=True)
    received_date: Mapped[date_ | None] = mapped_column(Date, nullable=True)
    listed_date: Mapped[date_ | None] = mapped_column(Date, nullable=True)
    # When a LOST/RETURNED unit is written off (books the loss in that month).
    write_off_date: Mapped[date_ | None] = mapped_column(Date, nullable=True)
    cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    delivery_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    extra_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    status: Mapped[PurchaseStatus] = mapped_column(
        Enum(PurchaseStatus, name="purchase_status", native_enum=False, length=20),
        nullable=False,
        default=PurchaseStatus.ORDERED,
    )
    # Paid before bookkeeping started or from another account: no payment
    # transaction is created for it.
    paid_earlier: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Money back from the seller / carrier / insurer for a returned or lost unit.
    refund_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    refund_date: Mapped[date_ | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Clothing size as the seller wrote it (M, 48, 42.5, ...).
    size: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Informational only (e.g. a lot of 3 pairs): stock and stats still count
    # one row as one unit.
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    # Where the unit was bought (a listing or shop page); http(s) only.
    supplier_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    payment_transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    refund_transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )

    product: Mapped[TurnoverProduct] = relationship()
    sales: Mapped[list["TurnoverSale"]] = relationship(back_populates="purchase", cascade="all, delete-orphan")
    # Ordered oldest first; the image bytes are deferred, so loading a unit
    # with its photos never pulls the images themselves.
    photos: Mapped[list["TurnoverPhoto"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="TurnoverPhoto.id"
    )


class TurnoverPhoto(Base, TimestampMixin):
    """One photo of a purchased unit, stored in the database so pg_dump and
    the JSON backup carry it. The client shrinks images before upload."""

    __tablename__ = "turnover_purchase_photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    purchase_id: Mapped[int] = mapped_column(
        ForeignKey("turnover_purchases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    content_type: Mapped[str] = mapped_column(String(50), nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)


class TurnoverSale(Base, TimestampMixin):
    __tablename__ = "turnover_sales"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    purchase_id: Mapped[int] = mapped_column(ForeignKey("turnover_purchases.id", ondelete="CASCADE"), nullable=False)
    sale_date: Mapped[date_] = mapped_column(Date, nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    commission: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    buyer_delivery: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    other_costs: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    status: Mapped[SaleStatus] = mapped_column(
        Enum(SaleStatus, name="sale_status", native_enum=False, length=20),
        nullable=False,
        default=SaleStatus.COMPLETED,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    income_transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    costs_transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )

    purchase: Mapped[TurnoverPurchase] = relationship(back_populates="sales")
