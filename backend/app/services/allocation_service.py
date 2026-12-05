"""Income allocation: CRUD for rule sets ("profiles"), the suggested split
of an incoming amount across envelope accounts, and posting that split as
real TRANSFER transactions.

Two kinds of profile (see models/enums.AllocationKind):
- PLAN_FILL — every rule carries a monthly plan; the amount tops envelopes
  up to their plan in priority order, counting what already reached each
  envelope this month as *net transfers* (in minus out), so moving money
  between envelopes is reflected and spending from an envelope is not.
- PERCENT — every rule carries a share of the amount, floored to whole
  units; rounding leftovers and unassigned percent go to the remainder
  account (or are reported as unallocated).
"""
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.account import Account
from app.models.allocation import AllocationProfile, AllocationRule
from app.models.enums import AllocationKind
from app.models.goal import Goal
from app.schemas.allocation import AllocationProfileInput, AllocationProfileRead, AllocationRuleRead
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
