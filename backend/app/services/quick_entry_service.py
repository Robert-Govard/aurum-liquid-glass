"""Quick entry: record an expense from a phone shortcut with a personal key.

The shortcut only knows a name and an amount, so the rest is guessed from
the user's own history:
  - category and account come from the newest earlier expense with the same
    name (case-insensitive, description or merchant), then from one whose
    name starts the new one or is started by it («Магнит» ↔ «Магнит у дома»);
  - with no such expense, the account is app_settings.quick_account_id, or
    else the first active checking account (then any active account), and
    the category stays empty for the user to fill in later.

When the shortcut lets the user pick (POST /quick/options, then labels in
the expense), the pick wins over the guess; the guess only goes first in
the lists. Labels are what the user sees: seeded English category names in
Russian (same words as the app's own translation), «Name (Parent)» when two
categories would read the same.

The key is a random string with an «aq_» prefix; only its SHA-256 is kept
(app_settings.quick_token_hash), the same way refresh tokens are stored."""
import re
import secrets
from datetime import date as date_
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_token
from app.models.account import Account
from app.models.category import Category
from app.models.enums import AccountType, CategoryKind, TransactionType
from app.models.settings import AppSettings
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.quick_entry import QuickExpenseInput, QuickExpenseResult, QuickOptions
from app.services.settings_service import get_or_create_app_settings

TOKEN_PREFIX = "aq_"
# A prefix match on anything shorter would be noise («М» matches everything).
MIN_PREFIX_LEN = 3
MAX_AMOUNT = Decimal("999999999999.99")

_CURRENCY_SIGNS = {"RUB": "₽", "USD": "$", "EUR": "€", "UAH": "₴", "KZT": "₸", "GBP": "£"}
# Everything a keyboard or a habit can put around a number: currency signs
# and words, plain and non-breaking spaces.
_AMOUNT_NOISE = re.compile(r"(руб(лей|ля|ль)?\.?|р\.|р|₽|rub|\$|€|\s|\u00a0|\u202f)", re.IGNORECASE)
# The amount at the end of a one-line entry: a space inside it only as a
# thousands separator («1 079,08»), so «iPhone 15 1000» is 1000, not 151000.
_TRAILING_NUMBER = re.compile(
    r"^(?P<name>.*?)[\s,]*(?P<amount>(?:\d{1,3}(?:[ \u00a0]\d{3})+|\d+)(?:[.,]\d{1,2})?)\s*(?:₽|р\.?|руб\.?)?\s*$"
)


# Seeded expense categories (db/seed.py) as the app shows them in Russian
# (frontend lib/i18n.ts, category.*); anything else is shown as stored.
_DEFAULT_CATEGORY_LABELS = {
    "Housing & Utilities": "Жильё и коммуналка",
    "Groceries": "Продукты",
    "Dining Out": "Кафе и рестораны",
    "Transportation": "Транспорт",
    "Health & Fitness": "Здоровье и фитнес",
    "Shopping": "Покупки",
    "Entertainment": "Развлечения",
    "Subscriptions": "Подписки",
}
NO_CATEGORY = "Без категории"


def category_label(name: str) -> str:
    # Stripped: a stray trailing space in a name would otherwise make the
    # label the shortcut sends back (trimmed) miss its category.
    name = name.strip()
    return _DEFAULT_CATEGORY_LABELS.get(name, name)


def issue_token() -> tuple[str, str]:
    """Returns (token, hash). The token is shown to the user once."""
    token = TOKEN_PREFIX + secrets.token_urlsafe(24)
    return token, hash_token(token)


async def user_for_token(session: AsyncSession, token: str) -> User | None:
    if not token.startswith(TOKEN_PREFIX):
        return None
    result = await session.execute(
        select(User).join(AppSettings, AppSettings.user_id == User.id).where(
            AppSettings.quick_token_hash == hash_token(token)
        )
    )
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        return None
    return user


def parse_amount(raw: str) -> Decimal:
    """«350», «350,50», «1 079.08», «350₽», «350 руб» → Decimal. 400 on
    anything else, zero or negative."""
    cleaned = _AMOUNT_NOISE.sub("", raw or "").replace(",", ".")
    try:
        amount = Decimal(cleaned)
    except InvalidOperation:
        raise HTTPException(status_code=400, detail="Сумма не распознана") from None
    if not amount.is_finite() or amount <= 0 or amount > MAX_AMOUNT:
        raise HTTPException(status_code=400, detail="Сумма должна быть больше нуля")
    return amount.quantize(Decimal("0.01"))


def split_text(text: str) -> tuple[str, str]:
    """«Магнит 350» → («Магнит», «350»). 400 when there's no amount or no
    name left in front of it."""
    match = _TRAILING_NUMBER.match((text or "").strip())
    if match is None or not match.group("name").strip():
        raise HTTPException(status_code=400, detail="Напишите название и сумму, например «Магнит 350»")
    return match.group("name").strip(), match.group("amount")


async def _active_account(session: AsyncSession, account_id: int | None, user_id: int) -> Account | None:
    if account_id is None:
        return None
    account = await session.get(Account, account_id)
    if account is None or account.user_id != user_id or account.is_archived:
        return None
    return account


async def _fallback_account(session: AsyncSession, settings: AppSettings, user_id: int) -> Account:
    account = await _active_account(session, settings.quick_account_id, user_id)
    if account is not None:
        return account
    result = await session.execute(
        select(Account)
        .where(Account.user_id == user_id, Account.is_archived.is_(False))
        .order_by(case((Account.type == AccountType.CHECKING, 0), else_=1), Account.id)
        .limit(1)
    )
    account = result.scalar_one_or_none()
    if account is None:
        raise HTTPException(status_code=400, detail="Сначала создайте счёт в Aurum")
    return account


async def _similar_expense(session: AsyncSession, user_id: int, name: str) -> Transaction | None:
    """Newest earlier expense with a category whose name is the same, or
    else one whose name starts the new one or is started by it."""
    needle = name.lower()
    base = (
        select(Transaction)
        .where(
            Transaction.user_id == user_id,
            Transaction.type == TransactionType.EXPENSE,
            Transaction.category_id.is_not(None),
        )
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .limit(1)
    )
    desc = func.lower(Transaction.description)
    merchant = func.lower(func.coalesce(Transaction.merchant, ""))
    exact = await session.execute(base.where(or_(desc == needle, merchant == needle)))
    found = exact.scalar_one_or_none()
    if found is not None or len(needle) < MIN_PREFIX_LEN:
        return found
    escaped = needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    prefix = await session.execute(
        base.where(
            or_(
                desc.like(escaped + "%", escape="\\"),
                # The old name starts the new one: «Магнит» for «Магнит у дома».
                func.strpos(needle, desc) == 1,
            ),
            func.length(Transaction.description) >= MIN_PREFIX_LEN,
        )
    )
    return prefix.scalar_one_or_none()


async def _category_labels(session: AsyncSession, user_id: int) -> list[tuple[str, Category]]:
    """Expense categories as (label, category), most used first. A label
    that two categories share gets its parent (or id) appended."""
    usage = (
        select(Transaction.category_id, func.count().label("n"))
        .where(Transaction.user_id == user_id)
        .group_by(Transaction.category_id)
        .subquery()
    )
    rows = (
        await session.execute(
            select(Category, func.coalesce(usage.c.n, 0))
            .outerjoin(usage, usage.c.category_id == Category.id)
            .where(Category.user_id == user_id, Category.kind == CategoryKind.EXPENSE)
            .order_by(func.coalesce(usage.c.n, 0).desc(), Category.name, Category.id)
        )
    ).all()
    categories = [row[0] for row in rows]
    names = {c.id: category_label(c.name) for c in categories}
    by_id = {c.id: c for c in categories}
    seen: dict[str, int] = {}
    for label in names.values():
        seen[label] = seen.get(label, 0) + 1
    result = []
    for c in categories:
        label = names[c.id]
        if seen[label] > 1:
            parent = by_id.get(c.parent_id) if c.parent_id else None
            label = f"{label} ({names[parent.id]})" if parent else f"{label} (#{c.id})"
        result.append((label, c))
    return result


async def _account_labels(session: AsyncSession, user_id: int) -> list[tuple[str, Account]]:
    accounts = (
        await session.execute(
            select(Account)
            .where(Account.user_id == user_id, Account.is_archived.is_(False))
            .order_by(case((Account.type == AccountType.CHECKING, 0), else_=1), Account.id)
        )
    ).scalars().all()
    # Stripped for the same reason as category_label.
    counts: dict[str, int] = {}
    for a in accounts:
        counts[a.name.strip()] = counts.get(a.name.strip(), 0) + 1
    return [(a.name.strip() if counts[a.name.strip()] == 1 else f"{a.name.strip()} (#{a.id})", a) for a in accounts]


def _first(items: list[str], first: str | None) -> list[str]:
    return ([first] + [i for i in items if i != first]) if first else items


async def options(session: AsyncSession, user: User, description: str | None) -> QuickOptions:
    """Both lists for the shortcut, the last same-name expense's category
    and account first (or the fallback account when the name is new)."""
    settings = await get_or_create_app_settings(session, user.id)
    categories = await _category_labels(session, user.id)
    accounts = await _account_labels(session, user.id)
    name = (description or "").strip()
    similar = await _similar_expense(session, user.id, name) if name else None

    suggested_category = next((label for label, c in categories if similar and c.id == similar.category_id), None)
    account = await _active_account(session, similar.account_id if similar else None, user.id)
    if account is None and accounts:
        account = await _fallback_account(session, settings, user.id)
    suggested_account = next((label for label, a in accounts if account and a.id == account.id), None)

    return QuickOptions(
        categories=_first([label for label, _ in categories], suggested_category) + [NO_CATEGORY],
        accounts=_first([label for label, _ in accounts], suggested_account),
        suggested_category=suggested_category,
        suggested_account=suggested_account,
    )


def _format_amount(amount: Decimal, currency: str) -> str:
    whole = f"{amount:,.2f}".replace(",", " ").replace(".00", "").replace(".", ",")
    sign = _CURRENCY_SIGNS.get(currency)
    return f"{whole} {sign}" if sign else f"{whole} {currency}"


async def record_expense(session: AsyncSession, user: User, payload: QuickExpenseInput) -> QuickExpenseResult:
    if payload.text and not (payload.description or payload.amount):
        name, raw_amount = split_text(payload.text)
    else:
        name, raw_amount = (payload.description or "").strip(), payload.amount or ""
    if not name:
        raise HTTPException(status_code=400, detail="Не указано, на что потрачено")
    amount = parse_amount(raw_amount)

    settings = await get_or_create_app_settings(session, user.id)
    similar = await _similar_expense(session, user.id, name)

    picked_account = (payload.account or "").strip()
    if picked_account:
        account = dict(await _account_labels(session, user.id)).get(picked_account)
        if account is None:
            raise HTTPException(status_code=400, detail=f"Счёт «{picked_account}» не найден")
    else:
        account = await _active_account(session, similar.account_id if similar else None, user.id)
        if account is None:
            account = await _fallback_account(session, settings, user.id)

    picked_category = (payload.category or "").strip()
    if picked_category == NO_CATEGORY:
        category = None
    elif picked_category:
        category = dict(await _category_labels(session, user.id)).get(picked_category)
        if category is None:
            raise HTTPException(status_code=400, detail=f"Категория «{picked_category}» не найдена")
    else:
        category = await session.get(Category, similar.category_id) if similar else None

    transaction = Transaction(
        user_id=user.id,
        account_id=account.id,
        category_id=category.id if category else None,
        type=TransactionType.EXPENSE,
        amount=amount,
        description=name[:255],
        notes="Быстрая запись с iPhone",
        date=payload.date or date_.today(),
    )
    session.add(transaction)
    await session.commit()

    parts = [f"{name} — {_format_amount(amount, settings.currency)}"]
    parts.append(category_label(category.name) if category else "без категории")
    parts.append(account.name)
    return QuickExpenseResult(
        id=transaction.id,
        description=transaction.description,
        amount=amount,
        date=transaction.date,
        account_id=account.id,
        account_name=account.name,
        category_id=category.id if category else None,
        category_name=category.name if category else None,
        message="Записано: " + " · ".join(parts),
    )
