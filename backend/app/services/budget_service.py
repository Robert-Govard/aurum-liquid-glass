"""Monthly category budgets: CRUD for the limits themselves, plus
get_budget_status(), which compares each limit against actual spend for a
given month — the data behind the Budget page's progress bars and the
budget_exceeded proactive alert (services/insights_service.py). A budget
linked to an envelope account also reports that account's balance at the end
of the month, which the page fills the bar from."""
import calendar
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.account import Account
from app.models.budget import Budget
from app.models.category import Category
from app.models.enums import CategoryKind, TransactionType
from app.models.transaction import Transaction, TransactionSplit
from app.schemas.budget import BudgetCreate, BudgetStatus, BudgetStatusResponse, BudgetUpdate
from app.services.scoped import get_owned_or_404, scoped
from app.services.settings_service import get_or_create_app_settings

_EAGER = (selectinload(Budget.category), selectinload(Budget.account))


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


async def _check_account(session: AsyncSession, account_id: int | None, user_id: int) -> None:
    """404 for an account that is missing or belongs to someone else."""
    if account_id is not None:
        await get_owned_or_404(session, Account, account_id, user_id, detail="Account not found")


async def balances_at(session: AsyncSession, account_ids: set[int], end: date) -> dict[int, Decimal]:
    """Balance of each account at the end of `end`'s day, with the same rules
    as account_service: income adds, expense subtracts, a transfer moves the
    amount from its source to its destination."""
    if not account_ids:
        return {}
    signed = case(
        (Transaction.type == TransactionType.INCOME, Transaction.amount),
        else_=-Transaction.amount,
    )
    outgoing = (
        select(Transaction.account_id, func.coalesce(func.sum(signed), 0))
        .where(Transaction.account_id.in_(account_ids), Transaction.date <= end)
        .group_by(Transaction.account_id)
    )
    incoming = (
        select(Transaction.transfer_account_id, func.coalesce(func.sum(Transaction.amount), 0))
        .where(
            Transaction.type == TransactionType.TRANSFER,
            Transaction.transfer_account_id.in_(account_ids),
            Transaction.date <= end,
        )
        .group_by(Transaction.transfer_account_id)
    )
    balances: dict[int, Decimal] = {account_id: Decimal("0") for account_id in account_ids}
    for account_id, amount in (await session.execute(outgoing)).all():
        balances[account_id] += amount
    for account_id, amount in (await session.execute(incoming)).all():
        balances[account_id] += amount
    return balances


def limit_from_percent(income: Decimal, percent: Decimal) -> Decimal:
    """The monthly limit a `percent` share of `income` gives, to the kopeck
    (half up: 10001 × 50% = 5000.50, 20000 × 33.33% = 6666.00). `income` is
    the base the percents share — see percent_base()."""
    return (income * percent / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


async def fixed_total(session: AsyncSession, user_id: int) -> Decimal:
    """Sum of this user's fixed budgets (percent IS NULL): the constant
    payments taken off the income before the percents share the rest."""
    stmt = scoped(select(func.coalesce(func.sum(Budget.monthly_limit), 0)), Budget, user_id).where(
        Budget.percent.is_(None)
    )
    return Decimal((await session.execute(stmt)).scalar_one())


async def percent_base(session: AsyncSession, user_id: int, income: Decimal) -> Decimal:
    """What percent budgets share: the income minus the fixed budgets, never
    below 0 (fixed costs over the income leave the percents nothing)."""
    return max(Decimal("0"), income - await fixed_total(session, user_id))


async def _income_or_400(session: AsyncSession, user_id: int) -> Decimal:
    income = (await get_or_create_app_settings(session, user_id)).monthly_income
    if income is None:
        raise HTTPException(status_code=400, detail="Set monthly income first")
    return income


async def recalc_percent_budgets(session: AsyncSession, user_id: int, income: Decimal) -> None:
    """Re-derive every percent budget's limit after the income or a fixed
    budget changed: each gets its share of percent_base(). Only this user's
    budgets; the caller commits."""
    await session.flush()
    base = await percent_base(session, user_id, income)
    result = await session.execute(scoped(select(Budget), Budget, user_id).where(Budget.percent.is_not(None)))
    for budget in result.scalars():
        budget.monthly_limit = limit_from_percent(base, budget.percent)


async def redistribute(session: AsyncSession, user_id: int) -> None:
    """After any budget change: re-share what the fixed budgets leave among
    the percent budgets. Without an income there is nothing to share.
    A running savings plan sets its role budgets' shares first."""
    # Imported here: savings_plan_service builds on this module.
    from app.services.savings_plan_service import assign_plan_percents

    income = (await get_or_create_app_settings(session, user_id)).monthly_income
    if income is not None:
        await assign_plan_percents(session, user_id)
        await recalc_percent_budgets(session, user_id, income)


async def list_budgets(session: AsyncSession, user_id: int) -> list[Budget]:
    stmt = scoped(select(Budget), Budget, user_id).options(*_EAGER).join(Category).order_by(Category.sort_order)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def create_budget(session: AsyncSession, payload: BudgetCreate, user_id: int) -> Budget:
    category = await get_owned_or_404(session, Category, payload.category_id, user_id, detail="Category not found")
    if category.kind != CategoryKind.EXPENSE:
        raise HTTPException(status_code=400, detail="Budgets can only be set on expense categories")

    existing = await session.execute(select(Budget).where(Budget.category_id == payload.category_id))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=400, detail=f"'{category.name}' already has a budget")
    await _check_account(session, payload.account_id, user_id)

    if payload.percent is not None:
        # Provisional; redistribute below sets the real share.
        await _income_or_400(session, user_id)
        monthly_limit = Decimal("0")
    elif payload.monthly_limit is not None:
        monthly_limit = payload.monthly_limit
    else:
        raise HTTPException(status_code=400, detail="Set either monthly_limit or percent")

    budget = Budget(
        category_id=payload.category_id,
        monthly_limit=monthly_limit,
        percent=payload.percent,
        account_id=payload.account_id,
        user_id=user_id,
    )
    session.add(budget)
    await redistribute(session, user_id)
    await session.commit()
    refreshed = await session.execute(select(Budget).options(*_EAGER).where(Budget.id == budget.id))
    return refreshed.scalar_one()


async def update_budget(session: AsyncSession, budget_id: int, payload: BudgetUpdate, user_id: int) -> Budget:
    # Imported here: savings_plan_service builds on this module.
    from app.services.savings_plan_service import is_managed

    budget = await get_owned_or_404(session, Budget, budget_id, user_id, detail="Budget not found")
    touches_share = (
        payload.percent is not None or payload.monthly_limit is not None or "percent" in payload.model_fields_set
    )
    if touches_share and await is_managed(session, user_id, budget_id):
        raise HTTPException(status_code=400, detail="This budget's share is set by the savings plan")
    if payload.percent is not None:
        # The limit is set by redistribute below, from the new share.
        await _income_or_400(session, user_id)
        budget.percent = payload.percent
    elif payload.monthly_limit is not None:
        # A fixed amount again: it no longer follows the income.
        budget.monthly_limit = payload.monthly_limit
        budget.percent = None
    elif "percent" in payload.model_fields_set:
        # percent: null alone — keep today's amount, stop following the income.
        budget.percent = None
    # Only touch the link when the request names it: a client that edits
    # just the limit must not silently unlink the envelope account.
    if "account_id" in payload.model_fields_set:
        await _check_account(session, payload.account_id, user_id)
        budget.account_id = payload.account_id
    await redistribute(session, user_id)
    await session.commit()
    refreshed = await session.execute(select(Budget).options(*_EAGER).where(Budget.id == budget_id))
    return refreshed.scalar_one()


async def delete_budget(session: AsyncSession, budget_id: int, user_id: int) -> None:
    budget = await get_owned_or_404(session, Budget, budget_id, user_id, detail="Budget not found")
    await session.delete(budget)
    await redistribute(session, user_id)
    await session.commit()


async def get_budget_status(session: AsyncSession, year: int, month: int, user_id: int) -> BudgetStatusResponse:
    start, end = _month_bounds(year, month)

    budgets = await list_budgets(session, user_id)
    income = (await get_or_create_app_settings(session, user_id)).monthly_income
    fixed = sum((budget.monthly_limit for budget in budgets if budget.percent is None), Decimal("0"))
    if not budgets:
        return BudgetStatusResponse(
            year=year, month=month, items=[], monthly_income=income, percent_base=income
        )

    # A budget on a top-level category covers its subcategories too — the
    # same rollup the Dashboard breakdown and the category report already do
    # (coalesce(parent_id, id) in dashboard_service/reports_service).
    # Counting only exact category_id matches meant a month could read as 900
    # spent on the Dashboard and 0 against its own budget. A subcategory that
    # has a budget of its own still tracks its own spending: both bars move,
    # each against its own limit.
    budget_category_ids = [b.category_id for b in budgets]
    children_by_parent: dict[int, list[int]] = defaultdict(list)
    child_rows = await session.execute(
        select(Category.id, Category.parent_id).where(Category.parent_id.in_(budget_category_ids))
    )
    for child_id, parent_id in child_rows.all():
        children_by_parent[parent_id].append(child_id)

    counted_ids = set(budget_category_ids).union(
        child_id for children in children_by_parent.values() for child_id in children
    )
    # A split transaction has category_id=NULL on its own row — its spend
    # lives on its split lines instead (see category_rollup.py), so a plain
    # sum on Transaction.category_id alone would silently under-count a
    # budget funded partly by split purchases.
    plain_stmt = (
        select(Transaction.category_id, func.coalesce(func.sum(Transaction.amount), 0))
        .where(
            Transaction.category_id.in_(counted_ids),
            Transaction.type == TransactionType.EXPENSE,
            Transaction.date >= start,
            Transaction.date <= end,
        )
        .group_by(Transaction.category_id)
    )
    split_stmt = (
        select(TransactionSplit.category_id, func.coalesce(func.sum(TransactionSplit.amount), 0))
        .join(Transaction, Transaction.id == TransactionSplit.transaction_id)
        .where(
            TransactionSplit.category_id.in_(counted_ids),
            Transaction.type == TransactionType.EXPENSE,
            Transaction.date >= start,
            Transaction.date <= end,
        )
        .group_by(TransactionSplit.category_id)
    )
    spent_by_category: dict[int, Decimal] = defaultdict(Decimal)
    for category_id, amount in (await session.execute(plain_stmt)).all():
        spent_by_category[category_id] += amount
    for category_id, amount in (await session.execute(split_stmt)).all():
        spent_by_category[category_id] += amount

    balances = await balances_at(session, {b.account_id for b in budgets if b.account_id is not None}, end)

    items = []
    for budget in budgets:
        spent = spent_by_category.get(budget.category_id, Decimal("0")) + sum(
            (spent_by_category.get(child_id, Decimal("0")) for child_id in children_by_parent[budget.category_id]),
            Decimal("0"),
        )
        percent = float(spent / budget.monthly_limit * 100) if budget.monthly_limit else 0.0
        items.append(
            BudgetStatus(
                budget_id=budget.id,
                category_id=budget.category_id,
                category_name=budget.category.name,
                category_color=budget.category.color,
                category_icon=budget.category.icon,
                monthly_limit=budget.monthly_limit,
                spent=spent,
                remaining=budget.monthly_limit - spent,
                percent=percent,
                is_over_budget=spent > budget.monthly_limit,
                account_id=budget.account_id,
                account_name=budget.account.name if budget.account is not None else None,
                account_balance=balances.get(budget.account_id) if budget.account_id is not None else None,
                percent_of_income=budget.percent,
            )
        )

    return BudgetStatusResponse(
        year=year,
        month=month,
        items=items,
        monthly_income=income,
        planned_total=sum((budget.monthly_limit for budget in budgets), Decimal("0")),
        fixed_total=fixed,
        percent_base=max(Decimal("0"), income - fixed) if income is not None else None,
    )
