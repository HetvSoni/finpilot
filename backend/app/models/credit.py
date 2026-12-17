from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.database.types import Money, Percent
from app.models.base import TimestampMixin


class CreditCard(TimestampMixin, Base):
    """``current_balance`` (amount owed) is recomputed from ``opening_balance``
    and the card's transactions (purchases increase it, payments decrease it)."""

    __tablename__ = "credit_cards"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    issuer: Mapped[str] = mapped_column(String(120))
    last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    credit_limit: Mapped[Decimal] = mapped_column(Money)
    opening_balance: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    current_balance: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    apr: Mapped[Decimal] = mapped_column(Percent, default=Decimal("0"))
    statement_day: Mapped[int] = mapped_column(Integer, default=1)
    due_day: Mapped[int] = mapped_column(Integer, default=25)
    reminder_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Set when the record was imported from a Plaid Sandbox connection.
    plaid_account_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    plaid_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("plaid_items.id", ondelete="SET NULL"), nullable=True, index=True
    )


class CreditPayment(TimestampMixin, Base):
    __tablename__ = "credit_payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    credit_card_id: Mapped[int] = mapped_column(ForeignKey("credit_cards.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("bank_accounts.id", ondelete="SET NULL"), nullable=True
    )
    amount: Mapped[Decimal] = mapped_column(Money)
    date: Mapped[date] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    transfer_group: Mapped[str] = mapped_column(String(36), index=True)
