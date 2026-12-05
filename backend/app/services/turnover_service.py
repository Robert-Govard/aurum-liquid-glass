"""«Оборот»: settings, products, purchases and sales — and the business-
account transactions purchases and sales own. Every write path that can
change money goes through sync_purchase_money / sync_sale_money before the
commit, so a purchase or sale and its transactions never disagree."""
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.allocation import AllocationProfile
from app.models.category import Category
from app.models.enums import CategoryKind
from app.models.turnover import TurnoverProduct, TurnoverPurchase, TurnoverSettings
from app.schemas.turnover import ProductInput, ProductRead, ProductUpdate, TurnoverSettingsUpdate
from app.services.scoped import get_owned_or_404, scoped

# (settings attribute, category name, kind, icon, color) for the categories
# the generated transactions use. Created per user, by name, only if missing.
_CATEGORIES: tuple[tuple[str, str, CategoryKind, str, str], ...] = (
    ("purchase_category_id", "Закупка товара", CategoryKind.EXPENSE, "package", "#4a3aa7"),
    ("sale_category_id", "Продажа товара", CategoryKind.INCOME, "package-check", "#1baf7a"),
    ("sale_costs_category_id", "Расходы на продажу", CategoryKind.EXPENSE, "receipt", "#eb6834"),
    ("refund_category_id", "Возврат за товар", CategoryKind.INCOME, "undo-2", "#2a78d6"),
)


# --- Settings ---------------------------------------------------------------


async def get_settings(session: AsyncSession, user_id: int) -> TurnoverSettings:
    settings = (
        await session.execute(scoped(select(TurnoverSettings), TurnoverSettings, user_id))
    ).scalar_one_or_none()
    if settings is None:
        settings = TurnoverSettings(user_id=user_id)
        session.add(settings)
        await session.commit()
        await session.refresh(settings)
    return settings


async def ensure_categories(session: AsyncSession, settings: TurnoverSettings, user_id: int) -> None:
    """Fills any unset category id: reuses an existing category with the
    same name and kind, otherwise creates it. Doesn't commit."""
    for attr, name, kind, icon, color in _CATEGORIES:
        if getattr(settings, attr) is not None:
            continue
        existing = (
            await session.execute(
                scoped(select(Category), Category, user_id).where(Category.name == name, Category.kind == kind)
            )
        ).scalars().first()
        if existing is None:
            existing = Category(name=name, kind=kind, icon=icon, color=color, sort_order=100, user_id=user_id)
            session.add(existing)
            await session.flush()
        setattr(settings, attr, existing.id)


async def update_settings(session: AsyncSession, payload: TurnoverSettingsUpdate, user_id: int) -> TurnoverSettings:
    settings = await get_settings(session, user_id)
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("business_account_id") is not None:
        await get_owned_or_404(session, Account, updates["business_account_id"], user_id, detail="Account not found")
    if updates.get("profit_profile_id") is not None:
        await get_owned_or_404(
            session, AllocationProfile, updates["profit_profile_id"], user_id, detail="Allocation profile not found"
        )
    for field, value in updates.items():
        setattr(settings, field, value)
    await ensure_categories(session, settings, user_id)
    await session.commit()
    await session.refresh(settings)
    return settings


# --- Products ---------------------------------------------------------------


async def _next_unit_code(session: AsyncSession, product: TurnoverProduct) -> str:
    count = (
        await session.execute(select(func.count()).where(TurnoverPurchase.product_id == product.id))
    ).scalar_one()
    return f"{product.code_prefix}-{count + 1:03d}"


async def product_to_read(session: AsyncSession, product: TurnoverProduct) -> ProductRead:
    return ProductRead(
        id=product.id,
        name=product.name,
        code_prefix=product.code_prefix,
        planned_cost=product.planned_cost,
        planned_price=product.planned_price,
        next_unit_code=await _next_unit_code(session, product),
    )


async def list_products(session: AsyncSession, user_id: int) -> list[TurnoverProduct]:
    stmt = scoped(select(TurnoverProduct), TurnoverProduct, user_id).order_by(TurnoverProduct.name)
    return list((await session.execute(stmt)).scalars().all())


async def _ensure_prefix_free(session: AsyncSession, prefix: str, user_id: int, exclude_id: int | None = None) -> None:
    stmt = scoped(select(TurnoverProduct.id), TurnoverProduct, user_id).where(TurnoverProduct.code_prefix == prefix)
    if exclude_id is not None:
        stmt = stmt.where(TurnoverProduct.id != exclude_id)
    if (await session.execute(stmt)).first() is not None:
        raise HTTPException(status_code=409, detail="A product with this ID prefix already exists")


async def create_product(session: AsyncSession, payload: ProductInput, user_id: int) -> TurnoverProduct:
    await _ensure_prefix_free(session, payload.code_prefix, user_id)
    product = TurnoverProduct(**payload.model_dump(), user_id=user_id)
    session.add(product)
    await session.commit()
    await session.refresh(product)
    return product


async def update_product(session: AsyncSession, product_id: int, payload: ProductUpdate, user_id: int) -> TurnoverProduct:
    product = await get_owned_or_404(session, TurnoverProduct, product_id, user_id, detail="Product not found")
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("code_prefix"):
        await _ensure_prefix_free(session, updates["code_prefix"], user_id, exclude_id=product.id)
    for field, value in updates.items():
        setattr(product, field, value)
    await session.commit()
    await session.refresh(product)
    return product


async def delete_product(session: AsyncSession, product_id: int, user_id: int) -> None:
    product = await get_owned_or_404(session, TurnoverProduct, product_id, user_id, detail="Product not found")
    used = (
        await session.execute(select(TurnoverPurchase.id).where(TurnoverPurchase.product_id == product.id))
    ).first()
    if used is not None:
        raise HTTPException(status_code=409, detail="The product has purchases — delete them first")
    await session.delete(product)
    await session.commit()


def money(value: Decimal | None) -> Decimal:
    return value if value is not None else Decimal("0")
