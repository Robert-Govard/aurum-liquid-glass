from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session
from app.models.user import User
from app.schemas.savings_plan import SavingsPlanRead, SavingsPlanUpdate
from app.services.savings_plan_service import read_plan, refresh_goal_plan, update_plan

router = APIRouter(prefix="/savings-plan", tags=["savings-plan"])


@router.get("", response_model=SavingsPlanRead)
async def read_savings_plan(
    session: AsyncSession = Depends(get_session), current_user: User = Depends(get_current_user)
) -> SavingsPlanRead:
    await refresh_goal_plan(session, current_user.id)
    return await read_plan(session, current_user.id)


@router.put("", response_model=SavingsPlanRead)
async def update_savings_plan(
    payload: SavingsPlanUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> SavingsPlanRead:
    return await update_plan(session, payload, current_user.id)
