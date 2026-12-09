"""Income allocation: CRUD for rule sets ("profiles"), the suggested split
of an incoming amount across envelope accounts, and posting that split as
real TRANSFER transactions.

Two kinds of profile (see models/enums.AllocationKind):
- PLAN_FILL — every rule carries a monthly plan; the amount tops envelopes
  up to their plan in priority order, counting what already reached each
  envelope this month as *net transfers* (in minus out), so moving money
  between envelopes is reflected and spending from an envelope is not.
  Exception: an envelope with a *fixed* budget (a constant monthly payment,
  e.g. a gym membership) also counts as covered by what was already paid
  in that budget's category this month — the larger of the two wins (see
  _fixed_budget_paid), so a bill paid before the allocation is not asked
  for again.
- PERCENT — every rule carries a share of the amount, floored to whole
  units; rounding leftovers and unassigned percent go to the remainder
  account (or are reported as unallocated).
"""
import calendar
from datetime import date
from decimal import ROUND_FLOOR, Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.account import Account
from app.models.allocation import AllocationProfile, AllocationRule
from app.models.budget import Budget
from app.models.category import Category
from app.models.enums import AllocationKind, TransactionType
from app.models.goal import Goal, GoalContribution
from app.models.transaction import Transaction, TransactionSplit
from app.schemas.allocation import (
    AllocationApplyRequest,
    AllocationApplyResult,
    AllocationPreviewLine,
    AllocationPreviewRequest,
    AllocationPreviewResponse,
    AllocationProfileInput,
    AllocationProfileRead,
    AllocationRuleRead,
)
from app.services.scoped import get_owned_or_404, scoped

_EAGER = (
    selectinload(AllocationProfile.rules).selectinload(AllocationRule.account),
    selectinload(AllocationProfile.rules).selectinload(AllocationRule.goal),
)


def to_read(profile: AllocationProfile) -> AllocationProfileRead:
    return AllocationProfileRead(
        id=profile.id,
        name=profile.name,
        kind=profile.kind,
        remainder_account_id=profile.remainder_account_id,
        sort_order=profile.sort_order,
        rules=[
            AllocationRuleRead(
                id=rule.id,
                account_id=rule.account_id,
                account_name=rule.account.name,
                goal_id=rule.goal_id,
                goal_name=rule.goal.name if rule.goal is not None else None,
                amount=rule.amount,
                percent=rule.percent,
                sort_order=rule.sort_order,
                amount_from_budget=rule.amount_from_budget,
            )
            for rule in profile.rules
        ],
    )


async def get_active_account_or_404(session: AsyncSession, account_id: int, user_id: int) -> Account:
    """An account the user owns and hasn't archived — archived envelopes
    can't receive new allocations. Same 404 for "missing", "someone else's"
    and "archived", like get_owned_or_404."""
    account = await get_owned_or_404(session, Account, account_id, user_id, detail="Account not found")
    if account.is_archived:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


async def _validate(session: AsyncSession, payload: AllocationProfileInput, user_id: int) -> None:
    seen: set[int] = set()
    percent_total = Decimal("0")
    for rule in payload.rules:
        if rule.account_id in seen:
            raise HTTPException(status_code=400, detail="An account can appear only once in a profile")
        seen.add(rule.account_id)
        await get_active_account_or_404(session, rule.account_id, user_id)
        if rule.goal_id is not None:
            await get_owned_or_404(session, Goal, rule.goal_id, user_id, detail="Goal not found")
        if payload.kind == AllocationKind.PLAN_FILL:
            # A rule fed from the budget may leave its own amount empty (it is
            # only a fallback then); a given amount must still be positive.
            if rule.amount_from_budget and rule.amount is None:
                continue
            if rule.amount is None or rule.amount <= 0:
                raise HTTPException(status_code=400, detail="Every rule needs a monthly plan above zero")
        else:
            if rule.percent is None or not (0 < rule.percent <= 100):
                raise HTTPException(status_code=400, detail="Every rule needs a percent between 0 and 100")
            percent_total += rule.percent
    if percent_total > 100:
        raise HTTPException(status_code=400, detail="Percentages add up to more than 100")
    if payload.remainder_account_id is not None:
        await get_active_account_or_404(session, payload.remainder_account_id, user_id)


def _build_rules(payload: AllocationProfileInput) -> list[AllocationRule]:
    is_plan = payload.kind == AllocationKind.PLAN_FILL
    return [
        AllocationRule(
            account_id=rule.account_id,
            goal_id=rule.goal_id,
            amount=rule.amount if is_plan else None,
            percent=None if is_plan else rule.percent,
            amount_from_budget=is_plan and rule.amount_from_budget,
            sort_order=index,
        )
        for index, rule in enumerate(payload.rules)
    ]


async def get_profile(session: AsyncSession, profile_id: int, user_id: int) -> AllocationProfile:
    stmt = scoped(select(AllocationProfile), AllocationProfile, user_id).where(AllocationProfile.id == profile_id)
    profile = (await session.execute(stmt.options(*_EAGER))).scalar_one_or_none()
    if profile is None:
        raise HTTPException(status_code=404, detail="Allocation profile not found")
    return profile


async def list_profiles(session: AsyncSession, user_id: int) -> list[AllocationProfile]:
    stmt = scoped(select(AllocationProfile), AllocationProfile, user_id).order_by(
        AllocationProfile.sort_order, AllocationProfile.id
    )
    return list((await session.execute(stmt.options(*_EAGER))).scalars().all())


async def create_profile(session: AsyncSession, payload: AllocationProfileInput, user_id: int) -> AllocationProfile:
    await _validate(session, payload, user_id)
    existing = await list_profiles(session, user_id)
    profile = AllocationProfile(
        name=payload.name,
        kind=payload.kind,
        remainder_account_id=payload.remainder_account_id,
        sort_order=len(existing),
        user_id=user_id,
        rules=_build_rules(payload),
    )
    session.add(profile)
    await session.commit()
    return await get_profile(session, profile.id, user_id)


async def replace_profile(
    session: AsyncSession, profile_id: int, payload: AllocationProfileInput, user_id: int
) -> AllocationProfile:
    profile = await get_profile(session, profile_id, user_id)
    await _validate(session, payload, user_id)
    profile.name = payload.name
    profile.kind = payload.kind
    profile.remainder_account_id = payload.remainder_account_id
    profile.rules = _build_rules(payload)
    await session.commit()
    session.expire_all()
    return await get_profile(session, profile_id, user_id)


async def delete_profile(session: AsyncSession, profile_id: int, user_id: int) -> None:
    profile = await get_profile(session, profile_id, user_id)
    await session.delete(profile)
    await session.commit()


async def _net_transfers(
    session: AsyncSession, account_ids: list[int], start: date, end: date, user_id: int
) -> dict[int, Decimal]:
    """Net TRANSFER flow per account within [start, end] (both inclusive, as _month_bounds returns them): money moved in
    minus money moved out. Income and expenses don't count — an envelope
    you've spent from is still "filled" for the month."""
    result: dict[int, Decimal] = {account_id: Decimal("0") for account_id in account_ids}
    if not account_ids:
        return result
    base = scoped(select(), Transaction, user_id).where(
        Transaction.type == TransactionType.TRANSFER,
        Transaction.date >= start,
        Transaction.date <= end,
    )
    incoming = base.add_columns(Transaction.transfer_account_id, func.sum(Transaction.amount)).where(
        Transaction.transfer_account_id.in_(account_ids)
    ).group_by(Transaction.transfer_account_id)
    outgoing = base.add_columns(Transaction.account_id, func.sum(Transaction.amount)).where(
        Transaction.account_id.in_(account_ids)
    ).group_by(Transaction.account_id)
    for account_id, total in (await session.execute(incoming)).all():
        result[account_id] += total
    for account_id, total in (await session.execute(outgoing)).all():
        result[account_id] -= total
    return result


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    """First and last day of the month, both inclusive. Kept local rather
    than imported from budget_service so a change there can't shift what
    counts as "already allocated" here."""
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


async def _budget_plans(session: AsyncSession, user_id: int) -> dict[int, Decimal]:
    """account id -> monthly_limit of the budget linked to it (this user's
    budgets only). Two budgets on one account: the lowest id wins, so the
    answer is stable."""
    stmt = (
        scoped(select(Budget.account_id, Budget.monthly_limit), Budget, user_id)
        .where(Budget.account_id.is_not(None))
        .order_by(Budget.id.desc())
    )
    # Iterating newest first lets the lowest id overwrite the rest.
    return {account_id: limit for account_id, limit in (await session.execute(stmt)).all()}


async def _fixed_budget_paid(session: AsyncSession, user_id: int, start: date, end: date) -> dict[int, Decimal]:
    """account id -> expenses paid within [start, end] in the category of
    the *fixed* budget (percent IS NULL) linked to that account, its
    subcategories and split lines included — the same rollup the budget
    page uses. Paid from any account: a gym fee paid straight from the main
    account still means the month's payment is done.

    Only fixed budgets: they stand for a constant bill, so "already paid"
    means "nothing left to set aside". A percent budget is a spending
    allowance, where spending some of it says nothing about the rest.
    Same "lowest budget id wins" rule as _budget_plans, so the plan and the
    payment always come from the same budget. Kept local for the same
    reason as _month_bounds."""
    stmt = (
        scoped(select(Budget.account_id, Budget.category_id, Budget.percent), Budget, user_id)
        .where(Budget.account_id.is_not(None))
        .order_by(Budget.id.desc())
    )
    linked: dict[int, tuple[int, Decimal | None]] = {}
    for account_id, category_id, percent in (await session.execute(stmt)).all():
        linked[account_id] = (category_id, percent)
    category_by_account = {
        account_id: category_id for account_id, (category_id, percent) in linked.items() if percent is None
    }
    if not category_by_account:
        return {}

    # Every category whose spending counts -> the budget category it rolls up to.
    root_of: dict[int, int] = {category_id: category_id for category_id in category_by_account.values()}
    child_rows = await session.execute(
        scoped(select(Category.id, Category.parent_id), Category, user_id).where(
            Category.parent_id.in_(set(root_of))
        )
    )
    for child_id, parent_id in child_rows.all():
        # A subcategory with a fixed budget of its own keeps its own total.
        root_of.setdefault(child_id, parent_id)

    in_month = (
        Transaction.type == TransactionType.EXPENSE,
        Transaction.date >= start,
        Transaction.date <= end,
    )
    # A split transaction has category_id=NULL on its own row; its spending
    # lives on the split lines (see category_rollup.py).
    plain = (
        scoped(select(Transaction.category_id, func.sum(Transaction.amount)), Transaction, user_id)
        .where(Transaction.category_id.in_(set(root_of)), *in_month)
        .group_by(Transaction.category_id)
    )
    split = (
        scoped(select(TransactionSplit.category_id, func.sum(TransactionSplit.amount)), Transaction, user_id)
        .join(Transaction, Transaction.id == TransactionSplit.transaction_id)
        .where(TransactionSplit.category_id.in_(set(root_of)), *in_month)
        .group_by(TransactionSplit.category_id)
    )
    paid_by_root: dict[int, Decimal] = {}
    for stmt_ in (plain, split):
        for category_id, total in (await session.execute(stmt_)).all():
            root = root_of[category_id]
            paid_by_root[root] = paid_by_root.get(root, Decimal("0")) + total
    return {
        account_id: paid_by_root.get(category_id, Decimal("0"))
        for account_id, category_id in category_by_account.items()
    }


def _floor(value: Decimal) -> Decimal:
    return value.quantize(Decimal("1"), rounding=ROUND_FLOOR)


async def preview_allocation(
    session: AsyncSession, payload: AllocationPreviewRequest, user_id: int
) -> AllocationPreviewResponse:
    profile = await get_profile(session, payload.profile_id, user_id)
    today = date.today()
    start, end = _month_bounds(payload.year or today.year, payload.month or today.month)
    already = await _net_transfers(session, [rule.account_id for rule in profile.rules], start, end, user_id)
    budget_plans = await _budget_plans(session, user_id) if profile.kind == AllocationKind.PLAN_FILL else {}
    paid = await _fixed_budget_paid(session, user_id, start, end) if profile.kind == AllocationKind.PLAN_FILL else {}

    def covered_of(rule: AllocationRule) -> Decimal:
        """What already counts toward the rule's plan this month: the net
        transfers, or — for an envelope with a fixed budget — what was paid
        in its category, whichever is larger. Not the sum: topping the
        envelope up and then paying the bill from it is one payment, not two."""
        return max(already[rule.account_id], paid.get(rule.account_id, already[rule.account_id]))

    def plan_of(rule: AllocationRule) -> tuple[Decimal, bool]:
        """(the rule's effective monthly plan, whether it came from a budget).
        A from-budget rule with no budget and no own amount plans 0, so the
        line still reads as a plan rather than as a percent line."""
        if rule.amount_from_budget and rule.account_id in budget_plans:
            return budget_plans[rule.account_id], True
        return rule.amount or Decimal("0"), False

    left = payload.amount
    suggested: list[Decimal] = []
    for rule in profile.rules:
        if rule.account.is_archived:
            # Archived after the profile was saved — apply would 404 on it.
            give = Decimal("0")
        elif profile.kind == AllocationKind.PLAN_FILL:
            need = max(Decimal("0"), plan_of(rule)[0] - covered_of(rule))
            give = min(need, left)
        else:
            give = min(_floor(payload.amount * (rule.percent or Decimal("0")) / 100), left)
        suggested.append(give)
        left -= give

    remainder = Decimal("0")
    unallocated = left
    remainder_account: Account | None = None
    if profile.remainder_account_id is not None:
        remainder_account = await session.get(Account, profile.remainder_account_id)
        if remainder_account is not None and remainder_account.is_archived:
            # An archived remainder account is treated as "none configured".
            remainder_account = None
    if remainder_account is not None:
        unallocated = Decimal("0")
        rule_accounts = [rule.account_id for rule in profile.rules]
        if remainder_account.id in rule_accounts:
            suggested[rule_accounts.index(remainder_account.id)] += left
        else:
            remainder = left

    return AllocationPreviewResponse(
        profile_id=profile.id,
        kind=profile.kind,
        amount=payload.amount,
        lines=[
            AllocationPreviewLine(
                account_id=rule.account_id,
                account_name=rule.account.name,
                goal_id=rule.goal_id,
                planned=plan_of(rule)[0] if profile.kind == AllocationKind.PLAN_FILL else None,
                planned_from_budget=profile.kind == AllocationKind.PLAN_FILL and plan_of(rule)[1],
                percent=rule.percent if profile.kind == AllocationKind.PERCENT else None,
                already=already[rule.account_id],
                paid=paid.get(rule.account_id),
                covered=covered_of(rule) if profile.kind == AllocationKind.PLAN_FILL else already[rule.account_id],
                suggested=give,
                account_archived=rule.account.is_archived,
            )
            for rule, give in zip(profile.rules, suggested)
        ],
        remainder_account_id=remainder_account.id if remainder_account is not None else None,
        remainder_account_name=remainder_account.name if remainder_account is not None else None,
        remainder=remainder,
        unallocated=unallocated,
    )


async def apply_allocation(
    session: AsyncSession, payload: AllocationApplyRequest, user_id: int
) -> AllocationApplyResult:
    """Posts a (possibly hand-edited) split as one TRANSFER per non-zero
    line, plus a goal contribution for lines linked to a goal. Everything is
    validated before anything is added, and committed once — a bad line
    leaves no partial allocation behind."""
    await get_active_account_or_404(session, payload.source_account_id, user_id)
    lines = [line for line in payload.lines if line.amount > 0]
    if not lines:
        raise HTTPException(status_code=400, detail="Nothing to allocate")
    accounts: dict[int, Account] = {}
    for line in lines:
        if line.account_id == payload.source_account_id:
            raise HTTPException(status_code=400, detail="Cannot allocate to the source account itself")
        accounts[line.account_id] = await get_active_account_or_404(session, line.account_id, user_id)
        if line.goal_id is not None:
            await get_owned_or_404(session, Goal, line.goal_id, user_id, detail="Goal not found")

    prefix = payload.note or "Allocation"
    contributions = 0
    for line in lines:
        session.add(
            Transaction(
                account_id=payload.source_account_id,
                transfer_account_id=line.account_id,
                type=TransactionType.TRANSFER,
                amount=line.amount,
                description=f"{prefix}: {accounts[line.account_id].name}"[:255],
                date=payload.date,
                user_id=user_id,
            )
        )
        if line.goal_id is not None:
            session.add(GoalContribution(goal_id=line.goal_id, amount=line.amount, date=payload.date, note=prefix))
            contributions += 1
    await session.commit()
    return AllocationApplyResult(transfers_created=len(lines), contributions_created=contributions)
