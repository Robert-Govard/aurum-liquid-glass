"""«Оборот» statistics, derived on the fly from purchases, sales and the
business account's transactions (nothing here is stored). Mirrors the
spreadsheet the section replaces:

- a unit is *paid* once it has a paid_date or is marked paid_earlier;
- it sits in inventory (at full cost) from then until it is sold (a
  completed sale), or written off as LOST / RETURNED;
- a write-off books full cost − refund as a loss in the month of
  write_off_date (falling back to refund_date, then the as-of date);
- capital = business-account balance + inventory value.
"""
from dataclasses import dataclass
from datetime import date as date_
from decimal import ROUND_DOWN, Decimal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.account import Account
from app.models.allocation import AllocationProfile
from app.models.enums import AllocationKind, PurchaseStatus, SaleStatus, TransactionType
from app.models.transaction import Transaction
from app.models.turnover import TurnoverProduct, TurnoverPurchase, TurnoverSale, TurnoverSettings
from app.schemas.turnover import (
    ForecastScenario,
    ProductRead,
    ProfitSplitRow,
    TurnoverMonthRow,
    TurnoverOverview,
)
from app.services.scoped import scoped
from app.services.turnover_service import (
    full_cost,
    get_settings,
    money,
    product_to_read,
    sale_costs,
    sale_net_profit,
)

ZERO = Decimal("0")
_IN_TRANSIT = {PurchaseStatus.PAID, PurchaseStatus.IN_TRANSIT}
_IN_STOCK = {PurchaseStatus.RECEIVED, PurchaseStatus.CHECKING, PurchaseStatus.IN_STOCK, PurchaseStatus.LISTED}
_WRITTEN_OFF = {PurchaseStatus.LOST, PurchaseStatus.RETURNED}
_FORECAST_HORIZON_MONTHS = 60


# --- Dates --------------------------------------------------------------------


def _month_start(d: date_) -> date_:
    return d.replace(day=1)


def _add_months(d: date_, months: int) -> date_:
    total = d.year * 12 + d.month - 1 + months
    return date_(total // 12, total % 12 + 1, 1)


def _month_end(month: date_) -> date_:
    return date_.fromordinal(_add_months(month, 1).toordinal() - 1)


# --- Loading ------------------------------------------------------------------


@dataclass
class _Data:
    settings: TurnoverSettings
    purchases: list[TurnoverPurchase]
    account_txns: list[Transaction]


async def _load(session: AsyncSession, user_id: int) -> _Data:
    settings = await get_settings(session, user_id)
    purchases = list(
        (
            await session.execute(
                scoped(select(TurnoverPurchase), TurnoverPurchase, user_id).options(
                    selectinload(TurnoverPurchase.product), selectinload(TurnoverPurchase.sales)
                )
            )
        )
        .scalars()
        .all()
    )
    account_txns: list[Transaction] = []
    if settings.business_account_id is not None:
        account_id = settings.business_account_id
        account_txns = list(
            (
                await session.execute(
                    scoped(select(Transaction), Transaction, user_id).where(
                        or_(Transaction.account_id == account_id, Transaction.transfer_account_id == account_id)
                    )
                )
            )
            .scalars()
            .all()
        )
    return _Data(settings, purchases, account_txns)


def _balance(data: _Data, as_of: date_) -> Decimal:
    account_id = data.settings.business_account_id
    total = ZERO
    for t in data.account_txns:
        if t.date > as_of:
            continue
        if t.type == TransactionType.INCOME and t.account_id == account_id:
            total += t.amount
        elif t.type == TransactionType.EXPENSE and t.account_id == account_id:
            total -= t.amount
        elif t.type == TransactionType.TRANSFER:
            if t.account_id == account_id:
                total -= t.amount
            if t.transfer_account_id == account_id:
                total += t.amount
    return total


# --- Per-unit facts -----------------------------------------------------------


def _completed_sale(p: TurnoverPurchase) -> TurnoverSale | None:
    return next((s for s in p.sales if s.status == SaleStatus.COMPLETED), None)


def _is_paid(p: TurnoverPurchase, as_of: date_) -> bool:
    if p.paid_date is not None:
        return p.paid_date <= as_of
    return p.paid_earlier


def _write_off_date(p: TurnoverPurchase, as_of: date_) -> date_ | None:
    if p.status not in _WRITTEN_OFF:
        return None
    return p.write_off_date or p.refund_date or as_of


def _write_off_amount(p: TurnoverPurchase) -> Decimal:
    return full_cost(p) - money(p.refund_amount)


def _in_inventory(p: TurnoverPurchase, at: date_, as_of: date_) -> bool:
    if not _is_paid(p, at):
        return False
    sale = _completed_sale(p)
    if sale is not None and sale.sale_date <= at:
        return False
    written_off = _write_off_date(p, as_of)
    return not (written_off is not None and written_off <= at)


def _inventory_value(data: _Data, at: date_, as_of: date_) -> Decimal:
    return sum((full_cost(p) for p in data.purchases if _in_inventory(p, at, as_of)), ZERO)


# --- Monthly ------------------------------------------------------------------


def _month_row(data: _Data, month: date_, as_of: date_) -> TurnoverMonthRow:
    end = _month_end(month)

    def in_month(d: date_ | None) -> bool:
        return d is not None and month <= d <= end

    bought = [p for p in data.purchases if in_month(p.paid_date)]
    sales = [s for p in data.purchases for s in p.sales if in_month(s.sale_date)]
    completed = [s for s in sales if s.status == SaleStatus.COMPLETED]
    write_offs = sum(
        (_write_off_amount(p) for p in data.purchases if in_month(_write_off_date(p, as_of))), ZERO
    )
    revenue = sum((s.price for s in completed), ZERO)
    cogs = sum((full_cost(s.purchase) for s in completed), ZERO)
    costs = sum((sale_costs(s) for s in sales), ZERO)
    capital_at = min(end, as_of)
    return TurnoverMonthRow(
        month=month,
        bought_count=len(bought),
        bought_sum=sum((p.cost for p in bought), ZERO),
        delivery_sum=sum((money(p.delivery_cost) + money(p.extra_cost) for p in bought), ZERO),
        received_count=sum(1 for p in data.purchases if in_month(p.received_date)),
        sold_count=len(completed),
        revenue=revenue,
        cogs=cogs,
        sale_costs=costs,
        write_offs=write_offs,
        net_profit=revenue - cogs - costs - write_offs,
        capital_end=_balance(data, capital_at) + _inventory_value(data, capital_at, as_of),
    )


def _first_month(data: _Data) -> date_ | None:
    dates = [d for p in data.purchases for d in (p.ordered_date, p.paid_date) if d is not None]
    if data.settings.start_date is not None:
        dates.append(data.settings.start_date)
    return _month_start(min(dates)) if dates else None


async def monthly(session: AsyncSession, user_id: int, as_of: date_) -> list[TurnoverMonthRow]:
    data = await _load(session, user_id)
    first = _first_month(data)
    if first is None:
        return []
    rows = []
    month, last = first, _month_start(as_of)
    while month <= last:
        rows.append(_month_row(data, month, as_of))
        month = _add_months(month, 1)
    return rows


# --- Overview -----------------------------------------------------------------


async def _profit_split(session: AsyncSession, data: _Data, profit: Decimal, user_id: int) -> list[ProfitSplitRow]:
    profile_id = data.settings.profit_profile_id
    if profile_id is None or profit <= 0:
        return []
    profile = (
        await session.execute(
            scoped(select(AllocationProfile), AllocationProfile, user_id)
            .where(AllocationProfile.id == profile_id)
            .options(selectinload(AllocationProfile.rules))
        )
    ).scalar_one_or_none()
    if profile is None or profile.kind != AllocationKind.PERCENT:
        return []
    names = dict(
        (await session.execute(scoped(select(Account.id, Account.name), Account, user_id))).all()
    )
    return [
        ProfitSplitRow(
            account_id=rule.account_id,
            account_name=names.get(rule.account_id, ""),
            percent=money(rule.percent),
            amount=(profit * money(rule.percent) / 100).quantize(Decimal("0.01"), rounding=ROUND_DOWN),
        )
        for rule in profile.rules
    ]


def _warnings(data: _Data) -> list[str]:
    warnings = []
    if data.settings.business_account_id is None:
        warnings.append("no_business_account")
    if any(p.status in _WRITTEN_OFF and p.write_off_date is None for p in data.purchases):
        warnings.append("lost_without_date")
    if any(p.status == PurchaseStatus.SOLD and _completed_sale(p) is None for p in data.purchases):
        warnings.append("sold_without_sale")
    if any(
        (p.status in _IN_TRANSIT or p.status in _IN_STOCK) and p.paid_date is None and not p.paid_earlier
        for p in data.purchases
    ):
        warnings.append("paid_status_without_date")
    return warnings


async def overview(session: AsyncSession, user_id: int, as_of: date_) -> TurnoverOverview:
    data = await _load(session, user_id)
    purchases = data.purchases
    completed = [s for p in purchases for s in p.sales if s.status == SaleStatus.COMPLETED]
    all_sales = [s for p in purchases for s in p.sales]
    sales_profit = sum((sale_net_profit(s) for s in all_sales), ZERO)
    completed_profit = sum((sale_net_profit(s) for s in completed), ZERO)
    revenue = sum((s.price for s in completed), ZERO)
    gross = revenue - sum((full_cost(s.purchase) for s in completed), ZERO)
    write_offs = sum((_write_off_amount(p) for p in purchases if p.status in _WRITTEN_OFF), ZERO)

    in_transit = [p for p in purchases if p.status in _IN_TRANSIT and _is_paid(p, as_of)]
    in_stock = [p for p in purchases if p.status in _IN_STOCK]
    lost = [p for p in purchases if p.status == PurchaseStatus.LOST]
    lost_cost = sum((full_cost(p) for p in lost), ZERO)
    compensations = sum((money(p.refund_amount) for p in lost), ZERO)

    money_now = _balance(data, as_of)
    transit_value = sum((full_cost(p) for p in in_transit), ZERO)
    stock_value = sum((full_cost(p) for p in in_stock), ZERO)
    capital = money_now + transit_value + stock_value
    goal = data.settings.capital_goal
    this_month = _month_row(data, _month_start(as_of), as_of)

    return TurnoverOverview(
        as_of=as_of,
        capital=capital,
        money=money_now,
        in_transit_value=transit_value,
        in_stock_value=stock_value,
        capital_goal=goal,
        goal_progress=(capital / goal).quantize(Decimal("0.0001")) if goal > 0 else ZERO,
        revenue=revenue,
        gross_profit=gross,
        net_profit=sales_profit - write_offs,
        avg_profit_per_unit=(completed_profit / len(completed)).quantize(Decimal("0.01")) if completed else None,
        margin=(completed_profit / revenue).quantize(Decimal("0.0001")) if revenue > 0 else None,
        bought=sum(1 for p in purchases if _is_paid(p, as_of)),
        sold=len(completed),
        in_transit=len(in_transit),
        in_stock=len(in_stock),
        lost_count=len(lost),
        lost_cost=lost_cost,
        compensations=compensations,
        net_loss=compensations - lost_cost,
        this_month=this_month,
        prev_month=_month_row(data, _add_months(_month_start(as_of), -1), as_of),
        profit_split=await _profit_split(session, data, this_month.net_profit, user_id),
        warnings=_warnings(data),
    )


# --- Products -----------------------------------------------------------------


async def products_with_stats(session: AsyncSession, user_id: int, as_of: date_) -> list[ProductRead]:
    data = await _load(session, user_id)
    products = (
        await session.execute(
            scoped(select(TurnoverProduct), TurnoverProduct, user_id).order_by(TurnoverProduct.name)
        )
    ).scalars().all()
    result = []
    for product in products:
        read = await product_to_read(session, product)
        units = [p for p in data.purchases if p.product_id == product.id]
        sales = [s for p in units for s in p.sales]
        completed = [s for s in sales if s.status == SaleStatus.COMPLETED]
        read.bought = sum(1 for p in units if _is_paid(p, as_of))
        read.in_transit = sum(1 for p in units if p.status in _IN_TRANSIT and _is_paid(p, as_of))
        read.in_stock = sum(1 for p in units if p.status in _IN_STOCK)
        read.sold = len(completed)
        read.lost = sum(1 for p in units if p.status == PurchaseStatus.LOST)
        read.returned = sum(1 for p in units if p.status == PurchaseStatus.RETURNED)
        read.stock_value = sum(
            (full_cost(p) for p in units if p.status in _IN_STOCK or (p.status in _IN_TRANSIT and _is_paid(p, as_of))),
            ZERO,
        )
        read.revenue = sum((s.price for s in completed), ZERO)
        read.losses = sum((_write_off_amount(p) for p in units if p.status in _WRITTEN_OFF), ZERO)
        read.profit = sum((sale_net_profit(s) for s in sales), ZERO) - read.losses
        result.append(read)
    return result


# --- Forecast -----------------------------------------------------------------


def _simulate(
    sales_per_month: int,
    *,
    cash: Decimal,
    initial_units: int,
    unit_cost: Decimal,
    price: Decimal,
    costs: Decimal,
    delay: int,
    topup: Decimal,
    goal: Decimal,
    start: date_,
) -> ForecastScenario:
    """Month-by-month model (month 1 = next month): top-up arrives, units
    bought at least `delay` months ago are sold (up to N), then new units
    are bought with free cash only (up to N). A month that couldn't buy N
    units counts as a shortage. Current inventory is sellable from month 1."""
    held: list[int] = [1 - delay] * initial_units
    sold_total = 0
    reach: int | None = None
    sold_at_reach: int | None = None
    capital_12m, sold_12m, shortages_12m = ZERO, 0, 0
    per_unit_profit = price - costs - unit_cost
    for month in range(1, _FORECAST_HORIZON_MONTHS + 1):
        cash += topup
        sellable = [i for i, bought_in in enumerate(held) if bought_in <= month - delay]
        for i in reversed(sellable[:sales_per_month]):
            held.pop(i)
            cash += price - costs
            sold_total += 1
        bought = 0
        while unit_cost > 0 and bought < sales_per_month and cash >= unit_cost:
            cash -= unit_cost
            held.append(month)
            bought += 1
        capital = cash + unit_cost * len(held)
        if month <= 12:
            shortages_12m += 1 if unit_cost > 0 and bought < sales_per_month else 0
            if month == 12:
                capital_12m, sold_12m = capital, sold_total
        if reach is None and capital >= goal:
            reach, sold_at_reach = month, sold_total
        if reach is not None and month >= 12:
            break
    return ForecastScenario(
        sales_per_month=sales_per_month,
        reach_month=_add_months(start, reach) if reach is not None else None,
        months_to_goal=reach,
        sales_to_goal=sold_at_reach,
        profit_to_goal=per_unit_profit * sold_at_reach if sold_at_reach is not None else None,
        capital_12m=capital_12m,
        sold_12m=sold_12m,
        shortage_months_12m=shortages_12m,
    )


async def forecast(session: AsyncSession, user_id: int, as_of: date_) -> list[ForecastScenario]:
    data = await _load(session, user_id)
    s = data.settings
    initial_units = sum(1 for p in data.purchases if _in_inventory(p, as_of, as_of))
    return [
        _simulate(
            n,
            cash=_balance(data, as_of),
            initial_units=initial_units,
            unit_cost=s.forecast_unit_cost,
            price=s.forecast_sale_price,
            costs=s.forecast_sale_costs,
            delay=s.forecast_delay_months,
            topup=s.forecast_monthly_topup,
            goal=s.capital_goal,
            start=_month_start(as_of),
        )
        for n in (1, 2, 3)
    ]
