"""Quick entry: record an expense from a phone shortcut with a personal key.

The shortcut only knows a name and an amount, so the rest is guessed from
the user's own history:
  - category and account come from the newest earlier expense with the same
    name (case-insensitive, description or merchant), then from one whose
    name starts the new one or is started by it («Магнит» ↔ «Магнит у дома»);
  - with no such expense, the account is app_settings.quick_account_id, or
    else the first active checking account (then any active account), and
    the category stays empty for the user to fill in later.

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
from app.models.enums import AccountType, TransactionType
from app.models.settings import AppSettings
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.quick_entry import QuickExpenseInput, QuickExpenseResult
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
    account = await _active_account(session, similar.account_id if similar else None, user.id)
    if account is None:
        account = await _fallback_account(session, settings, user.id)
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
    parts.append(category.name if category else "без категории")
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
