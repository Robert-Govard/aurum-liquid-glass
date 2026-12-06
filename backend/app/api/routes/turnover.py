"""«Оборот» — resale bookkeeping (see services/turnover_service.py)."""
from datetime import date as date_

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session
from app.models.user import User
from app.schemas.turnover import (
    PhotoInput,
    PhotoRead,
    ProductInput,
    ProductRead,
    ProductUpdate,
    PurchaseInput,
    PurchaseRead,
    PurchaseUpdate,
    SaleInput,
    SaleRead,
    SaleUpdate,
    ForecastScenario,
    TurnoverMonthRow,
    TurnoverOverview,
    TurnoverSettingsRead,
    TurnoverSettingsUpdate,
)
from app.services import turnover_photo_service as photos
from app.services import turnover_service as service
from app.services import turnover_stats_service as stats

router = APIRouter(prefix="/turnover", tags=["turnover"])


@router.get("/settings", response_model=TurnoverSettingsRead)
async def read_settings(
    session: AsyncSession = Depends(get_session), current_user: User = Depends(get_current_user)
):
    return await service.get_settings(session, current_user.id)


@router.put("/settings", response_model=TurnoverSettingsRead)
async def update_settings_route(
    payload: TurnoverSettingsUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    return await service.update_settings(session, payload, current_user.id)


@router.get("/products", response_model=list[ProductRead])
async def read_products(
    session: AsyncSession = Depends(get_session), current_user: User = Depends(get_current_user)
) -> list[ProductRead]:
    return await stats.products_with_stats(session, current_user.id, date_.today())


@router.post("/products", response_model=ProductRead, status_code=201)
async def create_product_route(
    payload: ProductInput,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ProductRead:
    product = await service.create_product(session, payload, current_user.id)
    return await service.product_to_read(session, product)


@router.patch("/products/{product_id}", response_model=ProductRead)
async def update_product_route(
    product_id: int,
    payload: ProductUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ProductRead:
    product = await service.update_product(session, product_id, payload, current_user.id)
    return await service.product_to_read(session, product)


@router.delete("/products/{product_id}", status_code=204)
async def delete_product_route(
    product_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> None:
    await service.delete_product(session, product_id, current_user.id)


@router.get("/purchases", response_model=list[PurchaseRead])
async def read_purchases(
    session: AsyncSession = Depends(get_session), current_user: User = Depends(get_current_user)
) -> list[PurchaseRead]:
    return [service.purchase_to_read(p) for p in await service.list_purchases(session, current_user.id)]


@router.post("/purchases", response_model=PurchaseRead, status_code=201)
async def create_purchase_route(
    payload: PurchaseInput,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> PurchaseRead:
    return service.purchase_to_read(await service.create_purchase(session, payload, current_user.id))


@router.patch("/purchases/{purchase_id}", response_model=PurchaseRead)
async def update_purchase_route(
    purchase_id: int,
    payload: PurchaseUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> PurchaseRead:
    return service.purchase_to_read(await service.update_purchase(session, purchase_id, payload, current_user.id))


@router.delete("/purchases/{purchase_id}", status_code=204)
async def delete_purchase_route(
    purchase_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> None:
    await service.delete_purchase(session, purchase_id, current_user.id)


@router.post("/purchases/{purchase_id}/photos", response_model=PhotoRead, status_code=201)
async def add_photo_route(
    purchase_id: int,
    payload: PhotoInput,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> PhotoRead:
    photo = await photos.add_photo(session, purchase_id, payload, current_user.id)
    return PhotoRead(id=photo.id, purchase_id=photo.purchase_id)


@router.get("/photos/{photo_id}")
async def read_photo_route(
    photo_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    photo = await photos.get_photo(session, photo_id, current_user.id)
    # nosniff: the browser must treat the bytes only as the stored image type.
    return Response(
        content=photo.data,
        media_type=photo.content_type,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=86400"},
    )


@router.delete("/photos/{photo_id}", status_code=204)
async def delete_photo_route(
    photo_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> None:
    await photos.delete_photo(session, photo_id, current_user.id)


@router.get("/sales", response_model=list[SaleRead])
async def read_sales(
    session: AsyncSession = Depends(get_session), current_user: User = Depends(get_current_user)
) -> list[SaleRead]:
    return [service.sale_to_read(s) for s in await service.list_sales(session, current_user.id)]


@router.post("/sales", response_model=SaleRead, status_code=201)
async def create_sale_route(
    payload: SaleInput,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> SaleRead:
    return service.sale_to_read(await service.create_sale(session, payload, current_user.id))


@router.patch("/sales/{sale_id}", response_model=SaleRead)
async def update_sale_route(
    sale_id: int,
    payload: SaleUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> SaleRead:
    return service.sale_to_read(await service.update_sale(session, sale_id, payload, current_user.id))


@router.delete("/sales/{sale_id}", status_code=204)
async def delete_sale_route(
    sale_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> None:
    await service.delete_sale(session, sale_id, current_user.id)


# Statistics. `as_of` defaults to today; tests pin it.


@router.get("/overview", response_model=TurnoverOverview)
async def read_overview(
    as_of: date_ | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> TurnoverOverview:
    return await stats.overview(session, current_user.id, as_of or date_.today())


@router.get("/monthly", response_model=list[TurnoverMonthRow])
async def read_monthly(
    as_of: date_ | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[TurnoverMonthRow]:
    return await stats.monthly(session, current_user.id, as_of or date_.today())


@router.get("/forecast", response_model=list[ForecastScenario])
async def read_forecast(
    as_of: date_ | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[ForecastScenario]:
    return await stats.forecast(session, current_user.id, as_of or date_.today())
