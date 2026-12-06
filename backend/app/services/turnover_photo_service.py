"""«Оборот»: photos of a purchased unit. Each photo is checked to really be
the image type it claims (by its first bytes), capped in size and in count
per unit, and stored in the database next to the unit it belongs to."""
import base64
import binascii

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from app.models.turnover import TurnoverPhoto, TurnoverPurchase
from app.schemas.turnover import PhotoInput
from app.services.scoped import get_owned_or_404, scoped

MAX_PHOTOS_PER_UNIT = 10
# After the client has shrunk it a photo is a few hundred KB; 2 MB leaves
# room for a large PNG without letting the table grow without bound.
MAX_PHOTO_BYTES = 2 * 1024 * 1024


def _looks_like(content_type: str, raw: bytes) -> bool:
    if content_type == "image/jpeg":
        return raw.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return raw.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/webp":
        return raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
    return False


def decode_photo(payload: PhotoInput) -> bytes:
    """The photo's bytes, or 400/413 if they are not a real image of the
    declared type within the size cap. The backup restore uses it too."""
    try:
        raw = base64.b64decode(payload.data, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=400, detail="Photo data is not valid base64")
    if len(raw) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=413, detail="The photo is too large")
    if not _looks_like(payload.content_type, raw):
        raise HTTPException(status_code=400, detail="The file is not the image type it claims to be")
    return raw


async def add_photo(session: AsyncSession, purchase_id: int, payload: PhotoInput, user_id: int) -> TurnoverPhoto:
    await get_owned_or_404(session, TurnoverPurchase, purchase_id, user_id, detail="Purchase not found")
    raw = decode_photo(payload)
    count = (
        await session.execute(select(func.count(TurnoverPhoto.id)).where(TurnoverPhoto.purchase_id == purchase_id))
    ).scalar_one()
    if count >= MAX_PHOTOS_PER_UNIT:
        raise HTTPException(status_code=409, detail=f"A unit can have at most {MAX_PHOTOS_PER_UNIT} photos")
    photo = TurnoverPhoto(purchase_id=purchase_id, content_type=payload.content_type, data=raw, user_id=user_id)
    session.add(photo)
    await session.commit()
    return photo


async def get_photo(session: AsyncSession, photo_id: int, user_id: int) -> TurnoverPhoto:
    stmt = (
        scoped(select(TurnoverPhoto), TurnoverPhoto, user_id)
        .where(TurnoverPhoto.id == photo_id)
        .options(undefer(TurnoverPhoto.data))
    )
    photo = (await session.execute(stmt)).scalar_one_or_none()
    if photo is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    return photo


async def delete_photo(session: AsyncSession, photo_id: int, user_id: int) -> None:
    photo = await get_owned_or_404(session, TurnoverPhoto, photo_id, user_id, detail="Photo not found")
    await session.delete(photo)
    await session.commit()
