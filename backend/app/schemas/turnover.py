"""Request/response shapes for «Оборот» (see services/turnover_service.py
and services/turnover_stats_service.py for the rules behind them)."""
from datetime import date as date_
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import PurchaseStatus, SaleStatus

_Money = Field(default=None, ge=0, max_digits=14, decimal_places=2)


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


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    code_prefix: str | None = Field(default=None, min_length=1, max_length=20, pattern=r"^[A-Za-z0-9А-Яа-яЁё_]+$")
    planned_cost: Decimal | None = _Money
    planned_price: Decimal | None = _Money


class ProductRead(BaseModel):
    id: int
    name: str
    code_prefix: str
    planned_cost: Decimal | None
    planned_price: Decimal | None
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
