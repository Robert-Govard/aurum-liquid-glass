"""Income allocation: CRUD for rule sets ("profiles"), the suggested split
of an incoming amount across envelope accounts, and posting that split as
real TRANSFER transactions.

Two kinds of profile (see models/enums.AllocationKind):
- PLAN_FILL — every rule carries a monthly plan; the amount tops envelopes
  up to their plan in priority order. What already covers a plan:
  - an account with a linked budget: exactly what that budget's bar shows on
    the budget page — spent in its category this month plus the account's
    balance (see _budget_coverage), so a gym fee already paid, or money that
    is already sitting on the envelope, is not asked for again;
  - any other account: the month's *net transfers* (in minus out), so
    moving money between envelopes is reflected and spending is not.
- PERCENT — every rule carries a share of the amount, floored to whole
  units.
Whatever is left after the rules (the surplus, rounding leftovers,
unassigned percent) is split by the profile's remainder shares — e.g. 60%
investments / 40% day-to-day money — or reported as unallocated.
"""
import calendar
from datetime import date
from decimal import ROUND_FLOOR, Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.account import Account
from app.models.allocation import AllocationProfile, AllocationRemainderShare, AllocationRule
from app.models.budget import Budget
from app.models.enums import AllocationKind, TransactionType
from app.models.goal import Goal, GoalContribution
from app.models.transaction import Transaction
from app.schemas.allocation import (
    AllocationApplyRequest,
    AllocationApplyResult,
    AllocationPreviewLine,
    AllocationPreviewRequest,
    AllocationPreviewResponse,
    AllocationProfileInput,
    AllocationProfileRead,
    AllocationRemainderLine,
    AllocationRemainderShareInput,
    AllocationRemainderShareRead,
    AllocationRuleRead,
)
from app.services.budget_service import get_budget_status
from app.services.scoped import get_owned_or_404, scoped

_EAGER = (
    selectinload(AllocationProfile.rules).selectinload(AllocationRule.account),
    selectinload(AllocationProfile.rules).selectinload(AllocationRule.goal),
    selectinload(AllocationProfile.remainder_shares).selectinload(AllocationRemainderShare.account),
)

_HUNDRED = Decimal("100")


def single_remainder_account_id(profile: AllocationProfile) -> int | None:
    """The old one-account remainder, if that is what the shares amount to."""
    shares = profile.remainder_shares
    if len(shares) == 1 and shares[0].percent == _HUNDRED:
        return shares[0].account_id
    return None


def to_read(profile: AllocationProfile) -> AllocationProfileRead:
    return AllocationProfileRead(
        id=profile.id,
        name=profile.name,
        kind=profile.kind,
        remainder_account_id=single_remainder_account_id(profile),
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
        remainder_shares=[
            AllocationRemainderShareRead(
                account_id=share.account_id, account_name=share.account.name, percent=share.percent
            )
            for share in profile.remainder_shares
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
    shares = _shares_of(payload)
    seen_shares: set[int] = set()
    for share in shares:
        if share.account_id in seen_shares:
            raise HTTPException(status_code=400, detail="An account can get only one share of the remainder")
        seen_shares.add(share.account_id)
        await get_active_account_or_404(session, share.account_id, user_id)
    if shares and sum((share.percent for share in shares), Decimal("0")) != _HUNDRED:
        raise HTTPException(status_code=400, detail="Remainder shares must add up to 100%")


def _shares_of(payload: AllocationProfileInput) -> list[AllocationRemainderShareInput]:
    """The remainder split as given — or the legacy single remainder account
    as one share of 100%."""
    if payload.remainder_shares:
        return payload.remainder_shares
    if payload.remainder_account_id is not None:
        return [AllocationRemainderShareInput(account_id=payload.remainder_account_id, percent=_HUNDRED)]
    return []


def _build_shares(payload: AllocationProfileInput) -> list[AllocationRemainderShare]:
    return [
        AllocationRemainderShare(account_id=share.account_id, percent=share.percent, sort_order=index)
        for index, share in enumerate(_shares_of(payload))
    ]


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
        sort_order=len(existing),
        user_id=user_id,
        rules=_build_rules(payload),
        remainder_shares=_build_shares(payload),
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
    profile.rules = _build_rules(payload)
    profile.remainder_shares = _build_shares(payload)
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


async def _budget_coverage(
    session: AsyncSession, year: int, month: int, user_id: int
) -> dict[int, tuple[Decimal, Decimal]]:
    """account id -> (spent, balance) of the budget linked to that account,
    for the month — taken from budget_service.get_budget_status, i.e. the
    very numbers that budget's bar is drawn from on the budget page (spent in
    its category with subcategories and split lines, from any account, plus
    the envelope account's balance at the end of the month). Read from there
    on purpose, unlike _month_bounds: the allocation page has to agree with
    the budget page. Same "lowest budget id wins" rule as _budget_plans, so
    the plan and its coverage always come from one budget."""
    status = await get_budget_status(session, year, month, user_id)
    coverage: dict[int, tuple[Decimal, Decimal]] = {}
    for item in sorted(status.items, key=lambda entry: entry.budget_id, reverse=True):
        if item.account_id is not None:
            coverage[item.account_id] = (item.spent, item.account_balance or Decimal("0"))
    return coverage


def _split_remainder(
    left: Decimal, shares: list[AllocationRemainderShare]
) -> list[tuple[AllocationRemainderShare, Decimal]]:
    """Each share's part of `left`, floored to whole units; the last share
    also takes the rounding leftovers when the shares add up to 100% (a
    share lost with its account leaves its part unallocated instead)."""
    parts = [(share, _floor(left * share.percent / _HUNDRED)) for share in shares]
    if parts and sum((share.percent for share in shares), Decimal("0")) == _HUNDRED:
        last_share, last_part = parts[-1]
        parts[-1] = (last_share, last_part + left - sum((part for _, part in parts), Decimal("0")))
    return parts


def _floor(value: Decimal) -> Decimal:
    return value.quantize(Decimal("1"), rounding=ROUND_FLOOR)


async def preview_allocation(
    session: AsyncSession, payload: AllocationPreviewRequest, user_id: int
) -> AllocationPreviewResponse:
    profile = await get_profile(session, payload.profile_id, user_id)
    today = date.today()
    start, end = _month_bounds(payload.year or today.year, payload.month or today.month)
    already = await _net_transfers(session, [rule.account_id for rule in profile.rules], start, end, user_id)
    is_plan = profile.kind == AllocationKind.PLAN_FILL
    budget_plans = await _budget_plans(session, user_id) if is_plan else {}
    coverage = await _budget_coverage(session, start.year, start.month, user_id) if is_plan else {}

    def covered_of(rule: AllocationRule) -> Decimal:
        """What already counts toward the rule's plan this month: spent +
        balance for a budget-linked account (as on the budget page), the net
        transfers for any other."""
        if rule.account_id in coverage:
            spent, balance = coverage[rule.account_id]
            return spent + balance
        return already[rule.account_id]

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
        elif is_plan:
            need = max(Decimal("0"), plan_of(rule)[0] - covered_of(rule))
            give = min(need, left)
        else:
            give = min(_floor(payload.amount * (rule.percent or Decimal("0")) / 100), left)
        suggested.append(give)
        left -= give

    # The leftover, split by the profile's shares. A share whose account was
    # archived after the profile was saved is skipped — its part stays on
    # the source, like a missing share. A share on one of the rules' accounts
    # is folded into that line (as its surplus); the rest get rows of their own.
    rule_index = {rule.account_id: index for index, rule in enumerate(profile.rules)}
    surplus = [Decimal("0")] * len(profile.rules)
    live_shares = [share for share in profile.remainder_shares if not share.account.is_archived]
    remainder_lines: list[AllocationRemainderLine] = []
    remainder = Decimal("0")
    unallocated = left
    for share, part in _split_remainder(left, live_shares):
        unallocated -= part
        in_rules = share.account_id in rule_index
        if in_rules:
            surplus[rule_index[share.account_id]] += part
            suggested[rule_index[share.account_id]] += part
        else:
            remainder += part
        remainder_lines.append(
            AllocationRemainderLine(
                account_id=share.account_id,
                account_name=share.account.name,
                percent=share.percent,
                amount=part,
                in_rules=in_rules,
            )
        )

    def line_of(index: int, rule: AllocationRule) -> AllocationPreviewLine:
        spent, balance = coverage.get(rule.account_id, (None, None))
        return AllocationPreviewLine(
            account_id=rule.account_id,
            account_name=rule.account.name,
            goal_id=rule.goal_id,
            planned=plan_of(rule)[0] if is_plan else None,
            planned_from_budget=is_plan and plan_of(rule)[1],
            percent=rule.percent if profile.kind == AllocationKind.PERCENT else None,
            already=already[rule.account_id],
            spent=spent,
            balance=balance,
            covered=covered_of(rule) if is_plan else already[rule.account_id],
            suggested=suggested[index],
            surplus=surplus[index],
            account_archived=rule.account.is_archived,
        )

    return AllocationPreviewResponse(
        profile_id=profile.id,
        kind=profile.kind,
        amount=payload.amount,
        lines=[line_of(index, rule) for index, rule in enumerate(profile.rules)],
        remainder_lines=remainder_lines,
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
