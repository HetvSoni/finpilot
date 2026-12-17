from __future__ import annotations

from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.database.types import Money
from app.models.base import TimestampMixin


class BankAccount(TimestampMixin, Base):
    """A checking or savings account.

    ``current_balance`` / ``available_balance`` are cached values that are always
    recomputed from ``opening_balance`` + the account's transactions (see
    ``services.ledger.recalc_account``), which makes balance updates idempotent.
    """

    __tablename__ = "bank_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    account_type: Mapped[str] = mapped_column(String(20))  # checking | savings
    institution: Mapped[str] = mapped_column(String(120))
    account_number_mask: Mapped[str | None] = mapped_column(String(4), nullable=True)
    opening_balance: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    current_balance: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    available_balance: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    is_simulated_connection: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Set when the record was imported from a Plaid Sandbox connection.
    plaid_account_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    plaid_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("plaid_items.id", ondelete="SET NULL"), nullable=True, index=True
    )
