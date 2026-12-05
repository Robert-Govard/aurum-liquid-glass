"""«Оборот» — resale bookkeeping (see services/turnover_service.py)."""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session
from app.models.user import User
from app.schemas.turnover import (
    ProductInput,
    ProductRead,
    ProductUpdate,
    PurchaseInput,
    PurchaseRead,
    PurchaseUpdate,
    SaleInput,
    SaleRead,
    SaleUpdate,
    TurnoverSettingsRead,
    TurnoverSettingsUpdate,
)
from app.services import turnover_service as service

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
    products = await service.list_products(session, current_user.id)
    return [await service.product_to_read(session, p) for p in products]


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
