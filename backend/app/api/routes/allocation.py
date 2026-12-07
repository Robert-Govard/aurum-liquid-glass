from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session
from app.models.user import User
from app.schemas.allocation import (
    AllocationApplyRequest,
    AllocationApplyResult,
    AllocationPreviewRequest,
    AllocationPreviewResponse,
    AllocationProfileInput,
    AllocationProfileRead,
)
from app.services import allocation_service as service
from app.services.savings_plan_service import refresh_goal_plan

router = APIRouter(prefix="/allocation", tags=["allocation"])


@router.get("/profiles", response_model=list[AllocationProfileRead])
async def read_profiles(
    session: AsyncSession = Depends(get_session), current_user: User = Depends(get_current_user)
) -> list[AllocationProfileRead]:
    return [service.to_read(p) for p in await service.list_profiles(session, current_user.id)]


@router.post("/profiles", response_model=AllocationProfileRead, status_code=201)
async def create_profile_route(
    payload: AllocationProfileInput,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AllocationProfileRead:
    return service.to_read(await service.create_profile(session, payload, current_user.id))


@router.put("/profiles/{profile_id}", response_model=AllocationProfileRead)
async def replace_profile_route(
    profile_id: int,
    payload: AllocationProfileInput,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AllocationProfileRead:
    return service.to_read(await service.replace_profile(session, profile_id, payload, current_user.id))


@router.delete("/profiles/{profile_id}", status_code=204)
async def delete_profile_route(
    profile_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> None:
    await service.delete_profile(session, profile_id, current_user.id)


@router.post("/preview", response_model=AllocationPreviewResponse)
async def preview_route(
    payload: AllocationPreviewRequest,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AllocationPreviewResponse:
    # From-budget rules read the limits a goal plan may have to update first.
    await refresh_goal_plan(session, current_user.id)
    return await service.preview_allocation(session, payload, current_user.id)


@router.post("/apply", response_model=AllocationApplyResult, status_code=201)
async def apply_route(
    payload: AllocationApplyRequest,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AllocationApplyResult:
    return await service.apply_allocation(session, payload, current_user.id)
