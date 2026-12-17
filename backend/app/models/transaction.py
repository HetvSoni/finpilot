from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.database.types import Money
from app.models.base import TimestampMixin


class TransactionCategory(TimestampMixin, Base):
    """System categories have ``user_id = NULL``; users may add their own."""

    __tablename__ = "transaction_categories"
    __table_args__ = (UniqueConstraint("user_id", "name", "type", name="uq_category_user_name_type"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True)
    name: Mapped[str] = mapped_column(String(60))
    type: Mapped[str] = mapped_column(String(10))  # income | expense
    icon: Mapped[str] = mapped_column(String(40), default="circle")
    color: Mapped[str] = mapped_column(String(9), default="#8a8f98")
    is_discretionary: Mapped[bool] = mapped_column(Boolean, default=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)


class Transaction(TimestampMixin, Base):
    """A single money movement.

    type:
      income / expense         -> everyday cash flow (counted in analytics)
      transfer_in / transfer_out -> linked legs of an internal transfer or a credit
                                   card payment (never counted as income/expense)

    Exactly one of ``account_id`` / ``credit_card_id`` is set.
    """

    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_user_date", "user_id", "date"),
        Index("ix_transactions_user_category", "user_id", "category_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("bank_accounts.id", ondelete="CASCADE"), index=True, nullable=True
    )
    credit_card_id: Mapped[int | None] = mapped_column(
        ForeignKey("credit_cards.id", ondelete="CASCADE"), index=True, nullable=True
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("transaction_categories.id", ondelete="SET NULL"), nullable=True
    )
    type: Mapped[str] = mapped_column(String(15))
    amount: Mapped[Decimal] = mapped_column(Money)
    description: Mapped[str] = mapped_column(String(200))
    date: Mapped[date] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    payment_method: Mapped[str] = mapped_column(String(20), default="debit_card")
    is_recurring: Mapped[bool] = mapped_column(Boolean, default=False)
    recurrence: Mapped[str | None] = mapped_column(String(12), nullable=True)
    is_pending: Mapped[bool] = mapped_column(Boolean, default=False)
    transfer_group: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    # manual | simulated_import | transfer | credit_payment | loan_repayment | seed
    source: Mapped[str] = mapped_column(String(20), default="manual")
    plaid_transaction_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)

    category: Mapped[TransactionCategory | None] = relationship(lazy="joined")
