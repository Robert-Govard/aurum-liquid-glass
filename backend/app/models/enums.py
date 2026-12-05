"""Shared enum types used by the ORM models and API schemas."""
import enum


class AccountType(str, enum.Enum):
    CHECKING = "checking"
    SAVINGS = "savings"
    CREDIT_CARD = "credit_card"
    CASH = "cash"
    INVESTMENT = "investment"
    OTHER = "other"


class CategoryKind(str, enum.Enum):
    INCOME = "income"
    EXPENSE = "expense"


class TransactionType(str, enum.Enum):
    INCOME = "income"
    EXPENSE = "expense"
    TRANSFER = "transfer"


class AssetClass(str, enum.Enum):
    """Net-worth categories tracked manually (Cash is derived from Account
    balances instead — see services/net_worth_service.py)."""

    INVESTMENTS = "investments"
    CRYPTO = "crypto"
    REAL_ESTATE = "real_estate"
    VEHICLES = "vehicles"
    PRECIOUS_METALS = "precious_metals"
    OTHER = "other"


class CapitalRole(str, enum.Enum):
    """How an asset behaves month to month — set by the user, not inferred:
    the same laptop can be a productive work tool (NEUTRAL) or dead weight
    (DRAIN) depending on how it's actually used, which isn't derivable from
    any stored data."""

    INCOME = "income"  # e.g. a rented-out apartment
    NEUTRAL = "neutral"  # e.g. a laptop used for work, furniture
    DRAIN = "drain"  # e.g. a personal car, an idle depreciating gadget


class RecurringFrequency(str, enum.Enum):
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    YEARLY = "yearly"


class CryptoTransactionType(str, enum.Enum):
    BUY = "buy"
    SELL = "sell"


class RiskLevel(str, enum.Enum):
    """Risk of loss, not asset class — set by the user, not inferred: real
    estate can be a paid-off primary home (LOW) or a leveraged rental
    (HIGH), the same asset_class doesn't determine which. Cash is always
    LOW (see services/net_worth_service.py) — it's the zero-risk anchor an
    80/20-style allocation rule is measured against."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class AllocationKind(str, enum.Enum):
    """How an allocation profile splits an incoming amount across envelope
    accounts (see services/allocation_service.py): PLAN_FILL tops each
    account up to its monthly plan in priority order, PERCENT gives each
    account a fixed share of the amount."""

    PLAN_FILL = "plan_fill"
    PERCENT = "percent"


class PurchaseStatus(str, enum.Enum):
    """Where one purchased unit is in «Оборот» (see models/turnover.py).
    The order follows the unit's normal path; LOST and RETURNED (sent back
    to the seller) are the two ways it leaves stock without being sold."""

    ORDERED = "ordered"
    PAID = "paid"
    IN_TRANSIT = "in_transit"
    RECEIVED = "received"
    CHECKING = "checking"
    IN_STOCK = "in_stock"
    LISTED = "listed"
    SOLD = "sold"
    LOST = "lost"
    RETURNED = "returned"


class SaleStatus(str, enum.Enum):
    """A sale either went through or the buyer returned the item."""

    COMPLETED = "completed"
    RETURNED = "returned"
