from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import AccountType


def _clean_bank(value: object) -> object:
    """Trim the bank name; a blank one means "no bank" (NULL)."""
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


class AccountBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    type: AccountType = AccountType.CHECKING
    currency: str = Field(default="USD", min_length=3, max_length=3)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    # Bank the account is held at, used to group the Accounts page.
    bank: str | None = Field(default=None, max_length=60)

    _bank = field_validator("bank", mode="before")(_clean_bank)


class AccountCreate(AccountBase):
    include_in_total: bool = True


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    type: AccountType | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    is_archived: bool | None = None
    include_in_total: bool | None = None
    # null or blank = remove the bank.
    bank: str | None = Field(default=None, max_length=60)

    _bank = field_validator("bank", mode="before")(_clean_bank)


class AccountRead(AccountBase):
    """Used wherever an account is embedded in another response (e.g.
    TransactionRead.account) — deliberately balance-less so adding a field
    here can never break an unrelated endpoint's serialization."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    is_archived: bool


class AccountWithBalance(AccountRead):
    """The Accounts page's shape — adds the live balance (see
    services/account_service.py), summed from Transaction rows rather than
    stored, the same "derive it" approach net_worth_service.py uses for
    Cash. Used only by /api/accounts' own endpoints, never nested."""

    balance: Decimal
    # Accounts-page-only too: whether the balance counts toward the page's
    # total (kept off AccountRead so nested reads stay as lean as before).
    include_in_total: bool
