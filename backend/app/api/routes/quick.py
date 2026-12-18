"""Quick entry routes: POST /quick/options and /quick/expense take the
personal key from an iPhone shortcut (Authorization: Bearer aq_…); the /quick/token and
/quick/settings routes are for the logged-in app (Settings page) to issue,
revoke and configure that key. See services/quick_entry_service.py."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session
from app.models.account import Account
from app.models.user import User
from app.schemas.quick_entry import (
    QuickEntrySettingsUpdate,
    QuickEntryStatus,
    QuickEntryToken,
    QuickExpenseInput,
    QuickExpenseResult,
    QuickOptions,
    QuickOptionsInput,
)
from app.services import quick_entry_service
from app.services.scoped import get_owned_or_404
from app.services.settings_service import get_or_create_app_settings

router = APIRouter(prefix="/quick", tags=["quick-entry"])

_bearer_scheme = HTTPBearer(auto_error=False)


async def get_quick_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    session: AsyncSession = Depends(get_session),
) -> User:
    user = None
    if credentials is not None:
        user = await quick_entry_service.user_for_token(session, credentials.credentials)
    if user is None:
        raise HTTPException(status_code=401, detail="Ключ быстрой записи не подходит — выпустите новый в настройках Aurum")
    return user


@router.post("/expense", response_model=QuickExpenseResult, status_code=201)
async def quick_expense(
    payload: QuickExpenseInput,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_quick_user),
) -> QuickExpenseResult:
    return await quick_entry_service.record_expense(session, user, payload)


@router.post("/options", response_model=QuickOptions)
async def quick_options(
    payload: QuickOptionsInput,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_quick_user),
) -> QuickOptions:
    """Category and account lists for the shortcut's two pickers (POST so
    the typed name travels in the body, not URL-encoded by the shortcut)."""
    return await quick_entry_service.options(session, user, payload.description)


@router.get("/token", response_model=QuickEntryStatus)
async def quick_status(
    session: AsyncSession = Depends(get_session), current_user: User = Depends(get_current_user)
) -> QuickEntryStatus:
    settings = await get_or_create_app_settings(session, current_user.id)
    return QuickEntryStatus(has_token=settings.quick_token_hash is not None, quick_account_id=settings.quick_account_id)


@router.post("/token", response_model=QuickEntryToken, status_code=201)
async def issue_quick_token(
    session: AsyncSession = Depends(get_session), current_user: User = Depends(get_current_user)
) -> QuickEntryToken:
    """Issues a new key; the previous one stops working at once."""
    settings = await get_or_create_app_settings(session, current_user.id)
    token, token_hash = quick_entry_service.issue_token()
    settings.quick_token_hash = token_hash
    await session.commit()
    return QuickEntryToken(token=token)


@router.delete("/token", status_code=204)
async def revoke_quick_token(
    session: AsyncSession = Depends(get_session), current_user: User = Depends(get_current_user)
) -> None:
    settings = await get_or_create_app_settings(session, current_user.id)
    settings.quick_token_hash = None
    await session.commit()


@router.patch("/settings", response_model=QuickEntryStatus)
async def update_quick_settings(
    payload: QuickEntrySettingsUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> QuickEntryStatus:
    if payload.quick_account_id is not None:
        await get_owned_or_404(session, Account, payload.quick_account_id, current_user.id)
    settings = await get_or_create_app_settings(session, current_user.id)
    settings.quick_account_id = payload.quick_account_id
    await session.commit()
    return QuickEntryStatus(has_token=settings.quick_token_hash is not None, quick_account_id=settings.quick_account_id)
