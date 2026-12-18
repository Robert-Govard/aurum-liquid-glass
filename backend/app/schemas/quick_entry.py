"""Quick entry: an expense recorded from an iPhone shortcut (Back Tap →
«what did you buy?» → «how much?») with a personal key instead of a
login session. See services/quick_entry_service.py."""
from datetime import date as date_
from decimal import Decimal

from pydantic import BaseModel, Field


class QuickExpenseInput(BaseModel):
    """Either `description` + `amount`, or one line of `text` such as
    «Магнит 350» (the last number in it is the amount). `amount` is a
    string on purpose: Shortcuts sends whatever the keyboard produced
    («350», «1 079,08», «350₽»), and the service parses it."""

    description: str | None = Field(default=None, max_length=255)
    amount: str | None = Field(default=None, max_length=40)
    text: str | None = Field(default=None, max_length=300)
    # The phone's own date (yyyy-MM-dd), so a purchase just after midnight
    # lands on the right day whatever timezone the server runs in.
    date: date_ | None = None


class QuickExpenseResult(BaseModel):
    id: int
    description: str
    amount: Decimal
    date: date_
    account_id: int
    account_name: str
    category_id: int | None
    category_name: str | None
    # Ready-made line for the shortcut's notification.
    message: str


class QuickEntryStatus(BaseModel):
    has_token: bool
    quick_account_id: int | None


class QuickEntryToken(BaseModel):
    # Shown once, right after it is issued; only its hash is stored.
    token: str


class QuickEntrySettingsUpdate(BaseModel):
    # NULL = no fixed fallback: the first active checking account.
    quick_account_id: int | None = None
