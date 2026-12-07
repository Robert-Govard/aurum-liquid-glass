from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session
from app.models.settings import AppSettings
from app.models.user import User
from app.schemas.settings import AppSettingsRead, AppSettingsUpdate
from app.services.budget_service import redistribute
from app.services.settings_service import get_or_create_app_settings

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=AppSettingsRead)
async def read_settings(
    session: AsyncSession = Depends(get_session), current_user: User = Depends(get_current_user)
) -> AppSettings:
    return await get_or_create_app_settings(session, current_user.id)


@router.patch("", response_model=AppSettingsRead)
async def update_settings(
    payload: AppSettingsUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AppSettings:
    settings = await get_or_create_app_settings(session, current_user.id)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(settings, field, value)
    # A new income re-derives every percent budget's limit in the same commit
    # (and re-applies a running savings plan first).
    if changes.get("monthly_income") is not None:
        await redistribute(session, current_user.id)
    await session.commit()
    await session.refresh(settings)
    return settings
