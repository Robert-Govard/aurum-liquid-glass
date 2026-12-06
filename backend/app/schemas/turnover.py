"""Request/response shapes for «Оборот» (see services/turnover_service.py
and services/turnover_stats_service.py for the rules behind them)."""
from datetime import date as date_
from decimal import Decimal
from typing import Literal

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import PurchaseStatus, SaleStatus

_Money = Field(default=None, ge=0, max_digits=14, decimal_places=2)

# A web address with a host and no spaces. Only http(s): anything else
# (javascript:, data:, ...) could run code when the link is opened.
_WEB_URL = re.compile(r"^https?://[^\s/?#]+[^\s]*$", re.IGNORECASE)


def clean_supplier_url(value: str | None) -> str | None:
    """Trims the link; an empty one means "no link"."""
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if len(value) > 500 or not _WEB_URL.match(value):
        raise ValueError("Enter a web address that starts with http:// or https://")
    return value


class TurnoverSettingsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    business_account_id: int | None
    start_date: date_ | None
    capital_goal: Decimal
    profit_profile_id: int | None
    purchase_category_id: int | None
    sale_category_id: int | None
    sale_costs_category_id: int | None
    refund_category_id: int | None
    forecast_unit_cost: Decimal
    forecast_sale_price: Decimal
    forecast_sale_costs: Decimal
    forecast_delay_months: int
    forecast_monthly_topup: Decimal


class TurnoverSettingsUpdate(BaseModel):
    """Partial update — only the fields sent change."""

    business_account_id: int | None = None
    start_date: date_ | None = None
    capital_goal: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    profit_profile_id: int | None = None
    forecast_unit_cost: Decimal | None = _Money
    forecast_sale_price: Decimal | None = _Money
    forecast_sale_costs: Decimal | None = _Money
    forecast_delay_months: int | None = Field(default=None, ge=0, le=12)
    forecast_monthly_topup: Decimal | None = _Money


class ProductInput(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    code_prefix: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9А-Яа-яЁё_]+$")
    planned_cost: Decimal | None = _Money
    planned_price: Decimal | None = _Money
    is_clothing: bool = False


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    code_prefix: str | None = Field(default=None, min_length=1, max_length=20, pattern=r"^[A-Za-z0-9А-Яа-яЁё_]+$")
    planned_cost: Decimal | None = _Money
    planned_price: Decimal | None = _Money
    is_clothing: bool | None = None


class ProductRead(BaseModel):
    id: int
    name: str
    code_prefix: str
    planned_cost: Decimal | None
    planned_price: Decimal | None
    is_clothing: bool = False
    next_unit_code: str
    # Per-product results (filled by turnover_stats_service).
    bought: int = 0
    in_transit: int = 0
    in_stock: int = 0
    sold: int = 0
    lost: int = 0
    returned: int = 0
    stock_value: Decimal = Decimal("0")
    revenue: Decimal = Decimal("0")
    profit: Decimal = Decimal("0")
    losses: Decimal = Decimal("0")


class PurchaseInput(BaseModel):
    product_id: int
    unit_code: str = Field(min_length=1, max_length=40)
    seller: str | None = Field(default=None, max_length=150)
    ordered_date: date_ | None = None
    paid_date: date_ | None = None
    received_date: date_ | None = None
    listed_date: date_ | None = None
    write_off_date: date_ | None = None
    cost: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    delivery_cost: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    extra_cost: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    status: PurchaseStatus = PurchaseStatus.ORDERED
    paid_earlier: bool = False
    refund_amount: Decimal | None = _Money
    refund_date: date_ | None = None
    notes: str | None = None
    size: str | None = Field(default=None, max_length=20)
    quantity: int = Field(default=1, ge=1, le=100000)
    supplier_url: str | None = None

    @field_validator("supplier_url")
    @classmethod
    def _clean_url(cls, value: str | None) -> str | None:
        return clean_supplier_url(value)


class PurchaseUpdate(BaseModel):
    """Partial update — only the fields sent change (send null to clear)."""

    product_id: int | None = None
    unit_code: str | None = Field(default=None, min_length=1, max_length=40)
    seller: str | None = Field(default=None, max_length=150)
    ordered_date: date_ | None = None
    paid_date: date_ | None = None
    received_date: date_ | None = None
    listed_date: date_ | None = None
    write_off_date: date_ | None = None
    cost: Decimal | None = _Money
    delivery_cost: Decimal | None = _Money
    extra_cost: Decimal | None = _Money
    status: PurchaseStatus | None = None
    paid_earlier: bool | None = None
    refund_amount: Decimal | None = _Money
    refund_date: date_ | None = None
    notes: str | None = None
    size: str | None = Field(default=None, max_length=20)
    quantity: int | None = Field(default=None, ge=1, le=100000)
    supplier_url: str | None = None

    @field_validator("supplier_url")
    @classmethod
    def _clean_url(cls, value: str | None) -> str | None:
        return clean_supplier_url(value)


class PurchaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    product_name: str
    unit_code: str
    seller: str | None
    ordered_date: date_ | None
    paid_date: date_ | None
    received_date: date_ | None
    listed_date: date_ | None
    write_off_date: date_ | None
    cost: Decimal
    delivery_cost: Decimal
    extra_cost: Decimal
    full_cost: Decimal
    status: PurchaseStatus
    paid_earlier: bool
    refund_amount: Decimal | None
    refund_date: date_ | None
    notes: str | None
    payment_transaction_id: int | None
    refund_transaction_id: int | None
    has_sale: bool
    size: str | None = None
    quantity: int = 1
    supplier_url: str | None = None
    product_is_clothing: bool = False
    # Oldest first; each image is served by GET /turnover/photos/{id}.
    photo_ids: list[int] = []


# Image types a unit photo may have. SVG is left out on purpose: it can carry
# scripts, and the photos are served from the app's own origin.
PhotoContentType = Literal["image/jpeg", "image/png", "image/webp"]


class PhotoInput(BaseModel):
    content_type: PhotoContentType
    # The image bytes, base64-encoded (the client shrinks the image first).
    data: str


class PhotoRead(BaseModel):
    id: int
    purchase_id: int


class SaleInput(BaseModel):
    purchase_id: int
    sale_date: date_
    price: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    commission: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    buyer_delivery: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    other_costs: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    status: SaleStatus = SaleStatus.COMPLETED
    notes: str | None = None


class SaleUpdate(BaseModel):
    sale_date: date_ | None = None
    price: Decimal | None = _Money
    commission: Decimal | None = _Money
    buyer_delivery: Decimal | None = _Money
    other_costs: Decimal | None = _Money
    status: SaleStatus | None = None
    notes: str | None = None


class SaleRead(BaseModel):
    id: int
    purchase_id: int
    unit_code: str
    product_name: str
    sale_date: date_
    price: Decimal
    commission: Decimal
    buyer_delivery: Decimal
    other_costs: Decimal
    status: SaleStatus
    notes: str | None
    full_cost: Decimal
    revenue: Decimal
    net_profit: Decimal
    margin: Decimal | None
    income_transaction_id: int | None
    costs_transaction_id: int | None


class TurnoverMonthRow(BaseModel):
    month: date_
    bought_count: int
    bought_sum: Decimal
    delivery_sum: Decimal
    received_count: int
    sold_count: int
    revenue: Decimal
    cogs: Decimal
    sale_costs: Decimal
    write_offs: Decimal
    net_profit: Decimal
    capital_end: Decimal


class ProfitSplitRow(BaseModel):
    account_id: int
    account_name: str
    percent: Decimal
    amount: Decimal


class TurnoverOverview(BaseModel):
    as_of: date_
    capital: Decimal
    money: Decimal
    in_transit_value: Decimal
    in_stock_value: Decimal
    capital_goal: Decimal
    goal_progress: Decimal
    revenue: Decimal
    gross_profit: Decimal
    net_profit: Decimal
    avg_profit_per_unit: Decimal | None
    margin: Decimal | None
    bought: int
    sold: int
    in_transit: int
    in_stock: int
    lost_count: int
    lost_cost: Decimal
    compensations: Decimal
    net_loss: Decimal
    this_month: TurnoverMonthRow
    prev_month: TurnoverMonthRow
    profit_split: list[ProfitSplitRow]
    # Codes: no_business_account, lost_without_date, sold_without_sale,
    # paid_status_without_date — the frontend turns them into text.
    warnings: list[str]


class ForecastScenario(BaseModel):
    sales_per_month: int
    reach_month: date_ | None
    months_to_goal: int | None
    sales_to_goal: int | None
    profit_to_goal: Decimal | None
    capital_12m: Decimal
    sold_12m: int
    shortage_months_12m: int
