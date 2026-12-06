"""«Оборот»: settings, products, purchases and sales — and the business-
account transactions purchases and sales own. Every write path that can
change money goes through sync_purchase_money / sync_sale_money before the
commit, so a purchase or sale and its transactions never disagree."""
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.allocation import AllocationProfile
from app.models.category import Category
from app.models.enums import CategoryKind, PurchaseStatus, SaleStatus, TransactionType
from app.models.transaction import Transaction
from app.models.turnover import TurnoverProduct, TurnoverPurchase, TurnoverSale, TurnoverSettings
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
    TurnoverSettingsUpdate,
)
from app.services.scoped import get_owned_or_404, scoped

# (settings attribute, category name, kind, icon, color) for the categories
# the generated transactions use. Created per user, by name, only if missing.
_CATEGORIES: tuple[tuple[str, str, CategoryKind, str, str], ...] = (
    ("purchase_category_id", "Закупка товара", CategoryKind.EXPENSE, "package", "#4a3aa7"),
    ("sale_category_id", "Продажа товара", CategoryKind.INCOME, "package-check", "#1baf7a"),
    ("sale_costs_category_id", "Расходы на продажу", CategoryKind.EXPENSE, "receipt", "#eb6834"),
    ("refund_category_id", "Возврат за товар", CategoryKind.INCOME, "undo-2", "#2a78d6"),
)


async def _flush_unique(session: AsyncSession, detail: str) -> None:
    """Flushes, turning a unique-index violation into 409. The pre-checks
    (_ensure_prefix_free, _ensure_unit_code_free) give the friendly error;
    this covers two saves racing past them at the same time."""
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail=detail) from None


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
    """Prefix + the number after the highest one in use (never the count of
    purchases: after a delete in the middle the count points at a code that
    is still taken). Codes without a numeric tail only add to the count."""
    codes = (
        await session.execute(select(TurnoverPurchase.unit_code).where(TurnoverPurchase.product_id == product.id))
    ).scalars().all()
    head = f"{product.code_prefix}-"
    numbers = [int(code[len(head):]) for code in codes if code.startswith(head) and code[len(head):].isdigit()]
    return f"{head}{max([len(codes), *numbers]) + 1:03d}"


async def product_to_read(session: AsyncSession, product: TurnoverProduct) -> ProductRead:
    return ProductRead(
        id=product.id,
        name=product.name,
        code_prefix=product.code_prefix,
        planned_cost=product.planned_cost,
        planned_price=product.planned_price,
        is_clothing=product.is_clothing,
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
    await _flush_unique(session, "A product with this ID prefix already exists")
    await session.commit()
    await session.refresh(product)
    return product


async def update_product(session: AsyncSession, product_id: int, payload: ProductUpdate, user_id: int) -> TurnoverProduct:
    product = await get_owned_or_404(session, TurnoverProduct, product_id, user_id, detail="Product not found")
    updates = payload.model_dump(exclude_unset=True)
    # Columns that can't be NULL keep their value when sent as null.
    for field in ("name", "code_prefix", "is_clothing"):
        if field in updates and updates[field] is None:
            del updates[field]
    if updates.get("code_prefix"):
        await _ensure_prefix_free(session, updates["code_prefix"], user_id, exclude_id=product.id)
    for field, value in updates.items():
        setattr(product, field, value)
    await _flush_unique(session, "A product with this ID prefix already exists")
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


# --- Linked transactions ----------------------------------------------------


async def _sync_linked(
    session: AsyncSession,
    current_id: int | None,
    *,
    wanted: bool,
    account_id: int | None,
    category_id: int | None,
    type_: TransactionType,
    amount: Decimal,
    date,
    description: str,
    source: str,
    user_id: int,
) -> int | None:
    """Makes the transaction behind one money link match what the purchase
    or sale says now: creates it, updates it in place, or deletes it.
    Returns the id to store on the owner (None when it shouldn't exist).
    An existing transaction keeps its account — changing the business
    account in settings only affects transactions created afterwards."""
    existing = await session.get(Transaction, current_id) if current_id is not None else None
    if not wanted or amount <= 0:
        if existing is not None:
            await session.delete(existing)
        return None
    if existing is None:
        if account_id is None:
            return None
        existing = Transaction(
            account_id=account_id,
            user_id=user_id,
            turnover_source=source,
            type=type_,
            amount=amount,
            date=date,
            description=description,
            category_id=category_id,
        )
        session.add(existing)
        await session.flush()
        return existing.id
    existing.type = type_
    existing.amount = amount
    existing.date = date
    existing.description = description
    return existing.id


def full_cost(purchase: TurnoverPurchase) -> Decimal:
    return money(purchase.cost) + money(purchase.delivery_cost) + money(purchase.extra_cost)


async def sync_purchase_money(session: AsyncSession, purchase: TurnoverPurchase, settings: TurnoverSettings) -> None:
    account_id = settings.business_account_id
    purchase.payment_transaction_id = await _sync_linked(
        session,
        purchase.payment_transaction_id,
        wanted=purchase.paid_date is not None and not purchase.paid_earlier,
        account_id=account_id,
        category_id=settings.purchase_category_id,
        type_=TransactionType.EXPENSE,
        amount=full_cost(purchase),
        date=purchase.paid_date,
        description=f"Закупка {purchase.unit_code}",
        source="purchase",
        user_id=purchase.user_id,
    )
    purchase.refund_transaction_id = await _sync_linked(
        session,
        purchase.refund_transaction_id,
        wanted=purchase.refund_date is not None and money(purchase.refund_amount) > 0,
        account_id=account_id,
        category_id=settings.refund_category_id,
        type_=TransactionType.INCOME,
        amount=money(purchase.refund_amount),
        date=purchase.refund_date,
        description=f"Возврат за {purchase.unit_code}",
        source="refund",
        user_id=purchase.user_id,
    )


# --- Purchases --------------------------------------------------------------


def purchase_to_read(purchase: TurnoverPurchase) -> PurchaseRead:
    return PurchaseRead.model_validate(
        {
            **{c.key: getattr(purchase, c.key) for c in TurnoverPurchase.__table__.columns},
            "product_name": purchase.product.name,
            "full_cost": full_cost(purchase),
            "has_sale": any(s.status == SaleStatus.COMPLETED for s in purchase.sales),
            "product_is_clothing": purchase.product.is_clothing,
            "photo_ids": [photo.id for photo in purchase.photos],
        }
    )


_PURCHASE_LOAD = (
    selectinload(TurnoverPurchase.product),
    selectinload(TurnoverPurchase.sales),
    selectinload(TurnoverPurchase.photos),
)


async def list_purchases(session: AsyncSession, user_id: int) -> list[TurnoverPurchase]:
    stmt = (
        scoped(select(TurnoverPurchase), TurnoverPurchase, user_id)
        .options(*_PURCHASE_LOAD)
        .order_by(TurnoverPurchase.id.desc())
    )
    return list((await session.execute(stmt)).scalars().all())


async def get_purchase(session: AsyncSession, purchase_id: int, user_id: int) -> TurnoverPurchase:
    stmt = (
        scoped(select(TurnoverPurchase), TurnoverPurchase, user_id)
        .where(TurnoverPurchase.id == purchase_id)
        .options(*_PURCHASE_LOAD)
        .execution_options(populate_existing=True)
    )
    purchase = (await session.execute(stmt)).scalar_one_or_none()
    if purchase is None:
        raise HTTPException(status_code=404, detail="Purchase not found")
    return purchase


async def _ensure_unit_code_free(
    session: AsyncSession, unit_code: str, user_id: int, exclude_id: int | None = None
) -> None:
    stmt = scoped(select(TurnoverPurchase.id), TurnoverPurchase, user_id).where(TurnoverPurchase.unit_code == unit_code)
    if exclude_id is not None:
        stmt = stmt.where(TurnoverPurchase.id != exclude_id)
    if (await session.execute(stmt)).first() is not None:
        raise HTTPException(status_code=409, detail="A purchase with this unit ID already exists")


async def create_purchase(session: AsyncSession, payload: PurchaseInput, user_id: int) -> TurnoverPurchase:
    await get_owned_or_404(session, TurnoverProduct, payload.product_id, user_id, detail="Product not found")
    await _ensure_unit_code_free(session, payload.unit_code, user_id)
    settings = await get_settings(session, user_id)
    purchase = TurnoverPurchase(**payload.model_dump(), user_id=user_id)
    session.add(purchase)
    await _flush_unique(session, "A purchase with this unit ID already exists")
    await sync_purchase_money(session, purchase, settings)
    await session.commit()
    return await get_purchase(session, purchase.id, user_id)


async def update_purchase(
    session: AsyncSession, purchase_id: int, payload: PurchaseUpdate, user_id: int
) -> TurnoverPurchase:
    purchase = await get_purchase(session, purchase_id, user_id)
    updates = payload.model_dump(exclude_unset=True)
    # Columns that can't be NULL keep their value when sent as null.
    for field in ("product_id", "unit_code", "cost", "delivery_cost", "extra_cost", "status", "paid_earlier", "quantity"):
        if field in updates and updates[field] is None:
            del updates[field]
    if "product_id" in updates:
        await get_owned_or_404(session, TurnoverProduct, updates["product_id"], user_id, detail="Product not found")
    if "unit_code" in updates:
        await _ensure_unit_code_free(session, updates["unit_code"], user_id, exclude_id=purchase.id)
    # A unit with a completed sale is «Продана» by that sale; its status is
    # changed by returning or deleting the sale, not by hand.
    if (
        updates.get("status", PurchaseStatus.SOLD) != PurchaseStatus.SOLD
        and any(s.status == SaleStatus.COMPLETED for s in purchase.sales)
    ):
        raise HTTPException(status_code=409, detail="The unit has a completed sale — return or delete the sale first")
    for field, value in updates.items():
        setattr(purchase, field, value)
    await _flush_unique(session, "A purchase with this unit ID already exists")
    settings = await get_settings(session, user_id)
    await sync_purchase_money(session, purchase, settings)
    await session.commit()
    return await get_purchase(session, purchase.id, user_id)


async def delete_purchase(session: AsyncSession, purchase_id: int, user_id: int) -> None:
    purchase = await get_purchase(session, purchase_id, user_id)
    linked = [purchase.payment_transaction_id, purchase.refund_transaction_id]
    for sale in purchase.sales:
        linked += [sale.income_transaction_id, sale.costs_transaction_id]
    await session.delete(purchase)
    await session.flush()
    for txn_id in linked:
        if txn_id is not None:
            txn = await session.get(Transaction, txn_id)
            if txn is not None:
                await session.delete(txn)
    await session.commit()


# --- Sales ------------------------------------------------------------------


def sale_costs(sale: TurnoverSale) -> Decimal:
    return money(sale.commission) + money(sale.buyer_delivery) + money(sale.other_costs)


def sale_revenue(sale: TurnoverSale) -> Decimal:
    return money(sale.price) if sale.status == SaleStatus.COMPLETED else Decimal("0")


def sale_net_profit(sale: TurnoverSale) -> Decimal:
    """Completed: price − sale costs − the unit's full cost. Returned: the
    sale costs are lost, nothing else (the unit is back in stock)."""
    if sale.status == SaleStatus.COMPLETED:
        return money(sale.price) - sale_costs(sale) - full_cost(sale.purchase)
    return -sale_costs(sale)


def sale_to_read(sale: TurnoverSale) -> SaleRead:
    revenue = sale_revenue(sale)
    profit = sale_net_profit(sale)
    return SaleRead(
        id=sale.id,
        purchase_id=sale.purchase_id,
        unit_code=sale.purchase.unit_code,
        product_name=sale.purchase.product.name,
        sale_date=sale.sale_date,
        price=sale.price,
        commission=sale.commission,
        buyer_delivery=sale.buyer_delivery,
        other_costs=sale.other_costs,
        status=sale.status,
        notes=sale.notes,
        full_cost=full_cost(sale.purchase),
        revenue=revenue,
        net_profit=profit,
        margin=(profit / revenue).quantize(Decimal("0.0001")) if revenue > 0 else None,
        income_transaction_id=sale.income_transaction_id,
        costs_transaction_id=sale.costs_transaction_id,
    )


async def sync_sale_money(session: AsyncSession, sale: TurnoverSale, settings: TurnoverSettings) -> None:
    unit = sale.purchase.unit_code
    sale.income_transaction_id = await _sync_linked(
        session,
        sale.income_transaction_id,
        wanted=sale.status == SaleStatus.COMPLETED,
        account_id=settings.business_account_id,
        category_id=settings.sale_category_id,
        type_=TransactionType.INCOME,
        amount=money(sale.price),
        date=sale.sale_date,
        description=f"Продажа {unit}",
        source="sale",
        user_id=sale.user_id,
    )
    sale.costs_transaction_id = await _sync_linked(
        session,
        sale.costs_transaction_id,
        wanted=True,
        account_id=settings.business_account_id,
        category_id=settings.sale_costs_category_id,
        type_=TransactionType.EXPENSE,
        amount=sale_costs(sale),
        date=sale.sale_date,
        description=f"Расходы на продажу {unit}",
        source="sale_costs",
        user_id=sale.user_id,
    )


_SALE_LOAD = (selectinload(TurnoverSale.purchase).selectinload(TurnoverPurchase.product),)


async def list_sales(session: AsyncSession, user_id: int) -> list[TurnoverSale]:
    stmt = (
        scoped(select(TurnoverSale), TurnoverSale, user_id)
        .options(*_SALE_LOAD)
        .order_by(TurnoverSale.sale_date.desc(), TurnoverSale.id.desc())
    )
    return list((await session.execute(stmt)).scalars().all())


async def get_sale(session: AsyncSession, sale_id: int, user_id: int) -> TurnoverSale:
    stmt = (
        scoped(select(TurnoverSale), TurnoverSale, user_id)
        .where(TurnoverSale.id == sale_id)
        .options(*_SALE_LOAD)
        .execution_options(populate_existing=True)
    )
    sale = (await session.execute(stmt)).scalar_one_or_none()
    if sale is None:
        raise HTTPException(status_code=404, detail="Sale not found")
    return sale


async def _ensure_sellable(session: AsyncSession, purchase: TurnoverPurchase, exclude_sale_id: int | None) -> None:
    if purchase.status in (PurchaseStatus.LOST, PurchaseStatus.RETURNED):
        raise HTTPException(status_code=409, detail="This unit is lost or returned to the seller")
    stmt = select(TurnoverSale.id).where(
        TurnoverSale.purchase_id == purchase.id, TurnoverSale.status == SaleStatus.COMPLETED
    )
    if exclude_sale_id is not None:
        stmt = stmt.where(TurnoverSale.id != exclude_sale_id)
    if (await session.execute(stmt)).first() is not None:
        raise HTTPException(status_code=409, detail="This unit is already sold")


def _apply_sale_to_stock(sale: TurnoverSale, was_completed: bool) -> None:
    """A completed sale marks its unit sold; a sale that stops being
    completed puts it back in stock. Editing a sale that was already a
    return leaves the unit alone — it may have been resold since."""
    if sale.status == SaleStatus.COMPLETED:
        sale.purchase.status = PurchaseStatus.SOLD
    elif was_completed and sale.purchase.status == PurchaseStatus.SOLD:
        sale.purchase.status = PurchaseStatus.IN_STOCK


async def create_sale(session: AsyncSession, payload: SaleInput, user_id: int) -> TurnoverSale:
    purchase = await get_purchase(session, payload.purchase_id, user_id)
    if payload.status == SaleStatus.COMPLETED:
        await _ensure_sellable(session, purchase, None)
    settings = await get_settings(session, user_id)
    sale = TurnoverSale(**payload.model_dump(), user_id=user_id)
    sale.purchase = purchase
    session.add(sale)
    await session.flush()
    _apply_sale_to_stock(sale, was_completed=False)
    await sync_sale_money(session, sale, settings)
    await session.commit()
    return await get_sale(session, sale.id, user_id)


async def update_sale(session: AsyncSession, sale_id: int, payload: SaleUpdate, user_id: int) -> TurnoverSale:
    sale = await get_sale(session, sale_id, user_id)
    updates = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None or k == "notes"}
    if updates.get("status") == SaleStatus.COMPLETED and sale.status != SaleStatus.COMPLETED:
        await _ensure_sellable(session, sale.purchase, sale.id)
    was_completed = sale.status == SaleStatus.COMPLETED
    for field, value in updates.items():
        setattr(sale, field, value)
    _apply_sale_to_stock(sale, was_completed)
    settings = await get_settings(session, user_id)
    await sync_sale_money(session, sale, settings)
    await session.commit()
    return await get_sale(session, sale.id, user_id)


async def delete_sale(session: AsyncSession, sale_id: int, user_id: int) -> None:
    sale = await get_sale(session, sale_id, user_id)
    if sale.status == SaleStatus.COMPLETED and sale.purchase.status == PurchaseStatus.SOLD:
        sale.purchase.status = PurchaseStatus.IN_STOCK
    linked = [sale.income_transaction_id, sale.costs_transaction_id]
    await session.delete(sale)
    await session.flush()
    for txn_id in linked:
        if txn_id is not None:
            txn = await session.get(Transaction, txn_id)
            if txn is not None:
                await session.delete(txn)
    await session.commit()
