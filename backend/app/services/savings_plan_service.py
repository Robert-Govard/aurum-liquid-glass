"""Savings plan: sets the shares of the three role budgets (business,
cushion, life) by itself. compute_shares() is the pure rule; the rest loads
and saves the plan and writes its shares into the budgets' `percent`, which
budget_service then turns into limits of what the fixed budgets leave.

Runs inside budget_service.redistribute(), so any change to the income or
the budgets re-applies the plan. The goal mode also depends on the cushion's
account balance, which moves with every transaction: refresh_goal_plan()
re-applies it whenever the budgets or the allocation are read."""
from datetime import date
from decimal import ROUND_CEILING, ROUND_HALF_UP, ROUND_UP, Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.budget import Budget
from app.models.savings_plan import SavingsPlan
from app.schemas.savings_plan import SavingsPlanRead, SavingsPlanUpdate, SavingsShares
from app.services.budget_service import balances_at, fixed_total, redistribute
from app.services.scoped import get_owned_or_404, scoped
from app.services.settings_service import get_or_create_app_settings

Shares = tuple[int, int, int]  # (business, cushion, life), whole percents

# (business, cushion, life) of what the fixed budgets leave.
PRESETS: dict[str, Shares] = {
    "no_cushion": (35, 45, 20),
    "has_cushion": (40, 25, 35),
}
# Goal with a date: the cushion never gets less than once it is full, and
# never more than this — business and life always keep 40% between them.
CUSHION_MIN = PRESETS["has_cushion"][1]
CUSHION_MAX = 60


def months_until(today: date, deadline: date) -> int:
    """Salary months left for the deadline, this one included; a deadline in
    this month or already past leaves one."""
    return max(1, (deadline.year - today.year) * 12 + deadline.month - today.month + 1)


def monthly_need(goal_amount: Decimal, saved: Decimal, goal_date: date, today: date) -> Decimal:
    """What the cushion needs a month to reach the goal by its date."""
    remaining = goal_amount - max(Decimal("0"), saved)
    if remaining <= 0:
        return Decimal("0")
    return remaining / months_until(today, goal_date)


def _split_rest(cushion: int) -> Shares:
    """Business and life share what the cushion leaves as in has_cushion."""
    business_weight, _, life_weight = PRESETS["has_cushion"]
    rest = 100 - cushion
    business = int((Decimal(rest) * business_weight / (business_weight + life_weight)).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP
    ))
    return business, cushion, rest - business


def _round(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def compute_shares(
    mode: str,
    *,
    goal_amount: Decimal | None,
    goal_date: date | None,
    saved: Decimal,
    base: Decimal,
    today: date,
) -> Shares | None:
    """The shares a plan sets; None when it sets none (manual, or a goal
    without an amount)."""
    if mode in PRESETS:
        return PRESETS[mode]
    if mode != "goal" or goal_amount is None:
        return None
    saved = max(Decimal("0"), saved)
    if saved >= goal_amount:
        return PRESETS["has_cushion"]

    if goal_date is not None:
        if base <= 0:
            return _split_rest(CUSHION_MAX)
        need = monthly_need(goal_amount, saved, goal_date, today)
        cushion = int((need / base * 100).to_integral_value(rounding=ROUND_CEILING))
        return _split_rest(min(CUSHION_MAX, max(CUSHION_MIN, cushion)))

    # No date: slide from "no cushion" to "has cushion" as the goal fills up.
    progress = saved / goal_amount
    start, end = PRESETS["no_cushion"], PRESETS["has_cushion"]
    business = _round(start[0] + (end[0] - start[0]) * progress)
    cushion = _round(start[1] + (end[1] - start[1]) * progress)
    return business, cushion, 100 - business - cushion


async def get_plan(session: AsyncSession, user_id: int) -> SavingsPlan | None:
    return (await session.execute(scoped(select(SavingsPlan), SavingsPlan, user_id))).scalar_one_or_none()


def _role_ids(plan: SavingsPlan) -> tuple[int, int, int] | None:
    ids = (plan.business_budget_id, plan.cushion_budget_id, plan.life_budget_id)
    return None if None in ids else ids  # type: ignore[return-value]


def _runs(plan: SavingsPlan | None) -> bool:
    """A plan that sets shares: not manual, and every role still in place."""
    return plan is not None and plan.mode != "manual" and _role_ids(plan) is not None


async def _role_budgets(session: AsyncSession, plan: SavingsPlan, user_id: int) -> list[Budget] | None:
    """The three role budgets in (business, cushion, life) order; None if
    any of them is gone."""
    ids = _role_ids(plan)
    if ids is None:
        return None
    rows = (await session.execute(scoped(select(Budget), Budget, user_id).where(Budget.id.in_(ids)))).scalars()
    by_id = {budget.id: budget for budget in rows}
    if len(by_id) != 3:
        return None
    return [by_id[budget_id] for budget_id in ids]


async def _saved(session: AsyncSession, cushion: Budget | None, today: date) -> Decimal | None:
    """Balance of the cushion budget's envelope account; None without one."""
    if cushion is None or cushion.account_id is None:
        return None
    return (await balances_at(session, {cushion.account_id}, today))[cushion.account_id]


async def _evaluate(
    session: AsyncSession, plan: SavingsPlan, user_id: int, today: date
) -> tuple[Shares | None, Decimal | None, Decimal | None]:
    """(shares, saved, monthly need) of a plan as the budgets stand now."""
    budgets = await _role_budgets(session, plan, user_id)
    cushion = budgets[1] if budgets else None
    if cushion is None and plan.cushion_budget_id is not None:
        cushion = (
            await session.execute(scoped(select(Budget), Budget, user_id).where(Budget.id == plan.cushion_budget_id))
        ).scalar_one_or_none()
    saved = await _saved(session, cushion, today)
    income = (await get_or_create_app_settings(session, user_id)).monthly_income
    need = None
    if plan.mode == "goal" and plan.goal_amount is not None and plan.goal_date is not None:
        need = monthly_need(plan.goal_amount, saved or Decimal("0"), plan.goal_date, today).quantize(
            Decimal("0.01"), rounding=ROUND_UP
        )
    if plan.mode == "manual" or budgets is None or income is None:
        return None, saved, need
    # What the percents share, with a role budget that is still a fixed
    # amount (before the plan's first run) counted among the percents.
    role_fixed = sum((budget.monthly_limit for budget in budgets if budget.percent is None), Decimal("0"))
    base = max(Decimal("0"), income - (await fixed_total(session, user_id) - role_fixed))
    shares = compute_shares(
        plan.mode,
        goal_amount=plan.goal_amount,
        goal_date=plan.goal_date,
        saved=saved or Decimal("0"),
        base=base,
        today=today,
    )
    return shares, saved, need


async def assign_plan_percents(session: AsyncSession, user_id: int, today: date | None = None) -> None:
    """Write the running plan's shares into its role budgets' percent. The
    caller (budget_service.redistribute) then re-derives the limits and
    commits. An idle plan, or one without an income, changes nothing."""
    # The session does not autoflush: a new plan or a deleted role budget
    # must reach the database before they are read back.
    await session.flush()
    plan = await get_plan(session, user_id)
    if not _runs(plan):
        return
    budgets = await _role_budgets(session, plan, user_id)
    if budgets is None:
        return
    shares, _, _ = await _evaluate(session, plan, user_id, today or date.today())
    if shares is None:
        return
    for budget, share in zip(budgets, shares):
        budget.percent = Decimal(share)


async def is_managed(session: AsyncSession, user_id: int, budget_id: int) -> bool:
    """Whether a running plan sets this budget's share."""
    plan = await get_plan(session, user_id)
    return _runs(plan) and budget_id in _role_ids(plan)  # type: ignore[operator]


async def refresh_goal_plan(session: AsyncSession, user_id: int) -> None:
    """Re-apply a goal plan before the budgets are read: the cushion's
    balance may have moved since the last change. Other modes depend only
    on what redistribute() already reacts to."""
    plan = await get_plan(session, user_id)
    if _runs(plan) and plan.mode == "goal":  # type: ignore[union-attr]
        await redistribute(session, user_id)
        await session.commit()


async def read_plan(session: AsyncSession, user_id: int, today: date | None = None) -> SavingsPlanRead:
    plan = await get_plan(session, user_id) or SavingsPlan(mode="manual", user_id=user_id)
    shares, saved, need = await _evaluate(session, plan, user_id, today or date.today())
    return SavingsPlanRead(
        mode=plan.mode,
        business_budget_id=plan.business_budget_id,
        cushion_budget_id=plan.cushion_budget_id,
        life_budget_id=plan.life_budget_id,
        goal_amount=plan.goal_amount,
        goal_date=plan.goal_date,
        shares=SavingsShares(business=shares[0], cushion=shares[1], life=shares[2]) if shares else None,
        saved=saved,
        monthly_to_cushion=need,
    )


async def update_plan(session: AsyncSession, payload: SavingsPlanUpdate, user_id: int) -> SavingsPlanRead:
    role_ids = [payload.business_budget_id, payload.cushion_budget_id, payload.life_budget_id]
    chosen = [budget_id for budget_id in role_ids if budget_id is not None]
    budgets = {
        budget_id: await get_owned_or_404(session, Budget, budget_id, user_id, detail="Budget not found")
        for budget_id in chosen
    }
    if len(set(chosen)) != len(chosen):
        raise HTTPException(status_code=400, detail="Each role needs its own budget")
    if payload.mode != "manual":
        if len(chosen) != 3:
            raise HTTPException(status_code=400, detail="Pick the business, cushion and life budgets")
        if (await get_or_create_app_settings(session, user_id)).monthly_income is None:
            raise HTTPException(status_code=400, detail="Set monthly income first")
    if payload.mode == "goal":
        if payload.goal_amount is None:
            raise HTTPException(status_code=400, detail="Set the goal amount")
        if budgets[payload.cushion_budget_id].account_id is None:  # type: ignore[index]
            raise HTTPException(status_code=400, detail="Link the cushion budget to an account first")

    plan = await get_plan(session, user_id)
    if plan is None:
        plan = SavingsPlan(user_id=user_id)
        session.add(plan)
    for field, value in payload.model_dump().items():
        setattr(plan, field, value)
    await redistribute(session, user_id)
    await session.commit()
    return await read_plan(session, user_id)
