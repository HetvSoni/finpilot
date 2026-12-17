from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.database.types import Money, Percent
from app.models.base import TimestampMixin


class Loan(TimestampMixin, Base):
    """``current_balance`` = ``opening_balance`` - sum(principal of repayments)."""

    __tablename__ = "loans"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    loan_type: Mapped[str] = mapped_column(String(20))  # student | personal | car | home | other
    lender: Mapped[str | None] = mapped_column(String(120), nullable=True)
    original_amount: Mapped[Decimal] = mapped_column(Money)
    opening_balance: Mapped[Decimal] = mapped_column(Money)
    current_balance: Mapped[Decimal] = mapped_column(Money)
    interest_rate: Mapped[Decimal] = mapped_column(Percent)
    monthly_payment: Mapped[Decimal] = mapped_column(Money)
    due_day: Mapped[int] = mapped_column(Integer, default=1)
    start_date: Mapped[date] = mapped_column(Date)
    expected_payoff_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    reminder_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Set when the record was imported from a Plaid Sandbox connection.
    plaid_account_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    plaid_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("plaid_items.id", ondelete="SET NULL"), nullable=True, index=True
    )


class LoanRepayment(TimestampMixin, Base):
    __tablename__ = "loan_repayments"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    loan_id: Mapped[int] = mapped_column(ForeignKey("loans.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("bank_accounts.id", ondelete="SET NULL"), nullable=True)
    transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    amount: Mapped[Decimal] = mapped_column(Money)
    principal_amount: Mapped[Decimal] = mapped_column(Money)
    interest_amount: Mapped[Decimal] = mapped_column(Money)
    date: Mapped[date] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
