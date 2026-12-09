"""Shape of a full-database backup file (see services/backup_service.py)."""
from datetime import date as date_
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    AccountType,
    AllocationKind,
    AssetClass,
    CapitalRole,
    CategoryKind,
    CryptoTransactionType,
    PurchaseStatus,
    RecurringFrequency,
    RiskLevel,
    SaleStatus,
    TransactionType,
)
from app.schemas.turnover import PhotoContentType


class AccountBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: AccountType
    currency: str
    color: str | None
    is_archived: bool
    # Defaulted so backups exported before this field existed still restore.
    include_in_total: bool = True
    # Defaulted so backups exported before bank names existed still restore.
    bank: str | None = None


class CategoryBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    kind: CategoryKind
    icon: str | None
    color: str
    sort_order: int
    is_default: bool
    # Defaulted so a backup exported before subcategories existed still
    # imports cleanly under the same format version.
    parent_id: int | None = None


class TagBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class TransactionBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    category_id: int | None
    transfer_account_id: int | None
    type: TransactionType
    amount: Decimal
    description: str
    merchant: str | None
    notes: str | None
    date: date_
    # Defaulted so a backup exported before tags existed still imports
    # cleanly under the same format version. Not a plain column — populated
    # explicitly in build_backup() from the `tags` relationship, since
    # from_attributes can't map a `tags` relationship to a `tag_ids` field.
    tag_ids: list[int] = Field(default_factory=list)
    # Defaulted so a backup exported before «Оборот» existed still imports
    # cleanly under the same format version.
    turnover_source: str | None = None


class TransactionSplitBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    transaction_id: int
    category_id: int | None
    amount: Decimal
    note: str | None


class AssetBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    asset_class: AssetClass
    currency: str
    notes: str | None
    # Defaulted so a backup exported before capital_role/monthly_cash_flow
    # existed still imports cleanly under the same format version.
    capital_role: CapitalRole = CapitalRole.NEUTRAL
    monthly_cash_flow: Decimal | None = None
    # Defaulted so a backup exported before risk_level existed still
    # imports cleanly under the same format version.
    risk_level: RiskLevel = RiskLevel.MEDIUM


class AssetValuationBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    value: Decimal
    as_of_date: date_


class CryptoPortfolioBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    color: str | None
    is_archived: bool


class CryptoHoldingBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    # asset_id doubles as this row's own primary key (see
    # models/crypto.py's CryptoHolding) — there's no separate `id`. No
    # quantity here — it's derived from crypto_transactions below, not
    # stored.
    asset_id: int
    # Defaulted so a backup exported before crypto portfolios existed still
    # imports cleanly under the same format version — restore_backup()
    # resolves a missing/unknown portfolio_id to an auto-created fallback
    # portfolio (see services/backup_service.py).
    portfolio_id: int | None = None
    coingecko_id: str
    symbol: str
    name: str
    thumb_url: str | None
    last_price: Decimal | None = None
    price_change_1h: Decimal | None = None
    price_change_24h: Decimal | None = None
    price_change_7d: Decimal | None = None
    # Defaulted so a backup exported before 30d/1y existed still imports
    # cleanly under the same format version.
    price_change_30d: Decimal | None = None
    price_change_1y: Decimal | None = None


class CryptoTransactionBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    type: CryptoTransactionType
    quantity: Decimal
    price_per_unit: Decimal
    date: date_
    note: str | None


class BudgetBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int
    monthly_limit: Decimal
    # Missing in backups made before envelope budgets: restored unlinked.
    account_id: int | None = None
    # Missing in backups made before income-based budgets: a fixed amount.
    percent: Decimal | None = None


class GoalBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    target_amount: Decimal
    target_date: date_ | None


class GoalContributionBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    goal_id: int
    amount: Decimal
    date: date_
    note: str | None


class RecurringTransactionBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    category_id: int | None
    transfer_account_id: int | None
    type: TransactionType
    amount: Decimal
    description: str
    merchant: str | None
    notes: str | None
    frequency: RecurringFrequency
    anchor_date: date_
    last_posted_date: date_ | None
    is_active: bool


class AllocationProfileBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    kind: AllocationKind
    # Only in backups exported before remainder shares existed (the model no
    # longer has the column, so new exports leave it None): restored as one
    # share of 100% when the backup carries no shares for the profile.
    remainder_account_id: int | None = None
    sort_order: int


class AllocationRemainderShareBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    profile_id: int
    account_id: int
    percent: Decimal
    sort_order: int


class AllocationRuleBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    profile_id: int
    account_id: int
    goal_id: int | None
    amount: Decimal | None
    percent: Decimal | None
    sort_order: int
    # Defaulted so backups exported before this flag existed still restore.
    amount_from_budget: bool = False


class AppSettingsBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    currency: str
    # Defaulted so a backup exported before these thresholds existed still
    # imports cleanly under the same format version.
    negative_cash_flow_threshold_months: int = 2
    net_worth_decline_threshold_months: int = 2
    # Defaulted so a backup exported before this threshold existed still
    # imports cleanly under the same format version.
    risky_allocation_threshold_percent: int = 20
    # Defaulted so a backup exported before idle-cash thresholds existed
    # still imports cleanly under the same format version.
    idle_cash_threshold_amount: Decimal = Decimal("1000")
    idle_cash_threshold_days: int = 60
    # Defaulted so a backup exported before monthly income existed still
    # imports cleanly under the same format version.
    monthly_income: Decimal | None = None


class TurnoverSettingsBackup(BaseModel):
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


class TurnoverProductBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code_prefix: str
    planned_cost: Decimal | None
    planned_price: Decimal | None
    # Defaulted: backups made before unit details restore as non-clothing.
    is_clothing: bool = False


class TurnoverPurchaseBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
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
    status: PurchaseStatus
    paid_earlier: bool
    refund_amount: Decimal | None
    refund_date: date_ | None
    notes: str | None
    payment_transaction_id: int | None
    refund_transaction_id: int | None
    size: str | None = None
    quantity: int = 1
    supplier_url: str | None = None


class TurnoverPhotoBackup(BaseModel):
    """A unit photo; `data` is the image bytes, base64-encoded."""

    id: int
    purchase_id: int
    content_type: PhotoContentType
    data: str


class TurnoverSaleBackup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    purchase_id: int
    sale_date: date_
    price: Decimal
    commission: Decimal
    buyer_delivery: Decimal
    other_costs: Decimal
    status: SaleStatus
    notes: str | None
    income_transaction_id: int | None
    costs_transaction_id: int | None


class BackupPayload(BaseModel):
    """A full, portable snapshot of every table. `aurum_backup_version` is
    checked on import so an incompatible/future file is rejected cleanly
    instead of half-applied."""

    aurum_backup_version: int
    exported_at: datetime
    app_version: str
    accounts: list[AccountBackup]
    categories: list[CategoryBackup]
    # Defaulted so a backup exported before tags existed still imports
    # cleanly under the same format version.
    tags: list[TagBackup] = Field(default_factory=list)
    transactions: list[TransactionBackup]
    # Defaulted so a backup exported before transaction splitting existed
    # still imports cleanly under the same format version.
    transaction_splits: list[TransactionSplitBackup] = Field(default_factory=list)
    assets: list[AssetBackup]
    asset_valuations: list[AssetValuationBackup]
    # Defaulted so a backup exported before crypto holdings/portfolios
    # existed still imports cleanly under the same format version.
    crypto_portfolios: list[CryptoPortfolioBackup] = Field(default_factory=list)
    crypto_holdings: list[CryptoHoldingBackup] = Field(default_factory=list)
    crypto_transactions: list[CryptoTransactionBackup] = Field(default_factory=list)
    # Defaulted so a backup exported before budgets existed still imports
    # cleanly under the same format version.
    budgets: list[BudgetBackup] = Field(default_factory=list)
    # Defaulted so a backup exported before goals existed still imports
    # cleanly under the same format version.
    goals: list[GoalBackup] = Field(default_factory=list)
    goal_contributions: list[GoalContributionBackup] = Field(default_factory=list)
    # Defaulted so a backup exported before recurring transactions existed
    # still imports cleanly under the same format version.
    recurring_transactions: list[RecurringTransactionBackup] = Field(default_factory=list)
    # Defaulted so a backup exported before income allocation existed still
    # imports cleanly under the same format version.
    allocation_profiles: list[AllocationProfileBackup] = Field(default_factory=list)
    allocation_rules: list[AllocationRuleBackup] = Field(default_factory=list)
    # Defaulted so backups exported before remainder shares existed restore.
    allocation_remainder_shares: list[AllocationRemainderShareBackup] = Field(default_factory=list)
    # Defaulted so a backup exported before the currency setting existed
    # still imports cleanly under the same format version.
    app_settings: AppSettingsBackup = Field(default_factory=lambda: AppSettingsBackup(currency="USD"))
    # Defaulted so a backup exported before «Оборот» existed still imports
    # cleanly under the same format version.
    turnover_settings: TurnoverSettingsBackup | None = None
    turnover_products: list[TurnoverProductBackup] = Field(default_factory=list)
    turnover_purchases: list[TurnoverPurchaseBackup] = Field(default_factory=list)
    turnover_sales: list[TurnoverSaleBackup] = Field(default_factory=list)
    # Defaulted: backups made before unit photos existed still import.
    turnover_photos: list[TurnoverPhotoBackup] = Field(default_factory=list)
