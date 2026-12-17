"""Request / response schemas for accounts, transactions, budgets, credit, debt,
goals and reminders."""
from __future__ import annotations

from datetime import date as Date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from app.schemas.common import (
    DayOfMonth, Last4, Name, NonNegMoney, ORMModel, PositiveMoney, Rate, ShortText, SignedMoney,
)

MIN_DATE = Date(1970, 1, 1)
MAX_DATE = Date(2100, 12, 31)


def _check_date(v: Date | None) -> Date | None:
    if v is not None and not (MIN_DATE <= v <= MAX_DATE):
        raise ValueError("Please enter a realistic date.")
    return v


# --------------------------------------------------------------------------- accounts

AccountType = Literal["checking", "savings"]


class AccountCreate(BaseModel):
    name: Name
    account_type: AccountType
    institution: Name
    account_number_mask: Last4 | None = None
    opening_balance: SignedMoney = 0
    notes: ShortText | None = None


class AccountUpdate(BaseModel):
    name: Name | None = None
    account_type: AccountType | None = None
    institution: Name | None = None
    account_number_mask: Last4 | None = None
    opening_balance: SignedMoney | None = None
    notes: ShortText | None = None


class AccountOut(ORMModel):
    id: int
    name: str
    account_type: str
    institution: str
    account_number_mask: str | None
    opening_balance: float
    current_balance: float
    available_balance: float
    is_simulated_connection: bool
    plaid_account_id: str | None = None  # set when imported via Plaid Sandbox
    notes: str | None
    created_at: datetime
    transaction_count: int = 0


class SimulatedConnectRequest(BaseModel):
    institution_id: Annotated[str, StringConstraints(max_length=40)]
    account_template_id: Annotated[str, StringConstraints(max_length=40)]
    nickname: Name | None = None
    consent: bool

    @field_validator("consent")
    @classmethod
    def must_consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Please confirm you understand this is a simulated connection.")
        return v


# --------------------------------------------------------------------------- transactions

PaymentMethod = Literal["debit_card", "credit_card", "cash", "bank_transfer", "check", "mobile_payment", "other"]
Recurrence = Literal["weekly", "biweekly", "monthly", "quarterly", "yearly"]


class TransactionCreate(BaseModel):
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    amount: PositiveMoney
    type: Literal["income", "expense"]
    category_id: int
    date: Date
    account_id: int | None = None
    credit_card_id: int | None = None
    notes: ShortText | None = None
    payment_method: PaymentMethod = "debit_card"
    is_recurring: bool = False
    recurrence: Recurrence | None = None
    is_pending: bool = False

    _d = field_validator("date")(_check_date)


class TransactionUpdate(BaseModel):
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)] | None = None
    amount: PositiveMoney | None = None
    type: Literal["income", "expense"] | None = None
    category_id: int | None = None
    date: Date | None = None
    account_id: int | None = None
    credit_card_id: int | None = None
    notes: ShortText | None = None
    payment_method: PaymentMethod | None = None
    is_recurring: bool | None = None
    recurrence: Recurrence | None = None
    is_pending: bool | None = None

    _d = field_validator("date")(_check_date)


class TransferCreate(BaseModel):
    from_account_id: int
    to_account_id: int
    amount: PositiveMoney
    date: Date
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None
    notes: ShortText | None = None

    _d = field_validator("date")(_check_date)


class CategoryOut(ORMModel):
    id: int
    name: str
    type: str
    icon: str
    color: str
    is_system: bool
    is_discretionary: bool


class CategoryCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    type: Literal["income", "expense"]
    color: Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")] = "#8a8f98"
    is_discretionary: bool = False


class TransactionOut(ORMModel):
    id: int
    description: str
    amount: float
    type: str
    category_id: int | None
    category_name: str | None = None
    category_color: str | None = None
    category_icon: str | None = None
    date: Date
    account_id: int | None
    account_name: str | None = None
    credit_card_id: int | None
    credit_card_name: str | None = None
    notes: str | None
    payment_method: str
    is_recurring: bool
    recurrence: str | None
    is_pending: bool
    transfer_group: str | None
    source: str
    is_locked: bool = False
    created_at: datetime


# --------------------------------------------------------------------------- budgets

class BudgetItemIn(BaseModel):
    category_id: int
    limit_amount: PositiveMoney


class BudgetCreate(BaseModel):
    year: Annotated[int, Field(ge=2000, le=2100)]
    month: Annotated[int, Field(ge=1, le=12)]
    name: Name = "Monthly budget"
    notes: ShortText | None = None
    items: Annotated[list[BudgetItemIn], Field(min_length=1, max_length=40)]

    @model_validator(mode="after")
    def unique_categories(self):
        ids = [i.category_id for i in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("Each category can only appear once in a budget.")
        return self


class BudgetUpdate(BaseModel):
    name: Name | None = None
    notes: ShortText | None = None
    items: Annotated[list[BudgetItemIn], Field(min_length=1, max_length=40)] | None = None

    @model_validator(mode="after")
    def unique_categories(self):
        if self.items:
            ids = [i.category_id for i in self.items]
            if len(ids) != len(set(ids)):
                raise ValueError("Each category can only appear once in a budget.")
        return self


class BudgetCopyRequest(BaseModel):
    from_year: Annotated[int, Field(ge=2000, le=2100)]
    from_month: Annotated[int, Field(ge=1, le=12)]
    to_year: Annotated[int, Field(ge=2000, le=2100)]
    to_month: Annotated[int, Field(ge=1, le=12)]


# --------------------------------------------------------------------------- credit

class CreditCardCreate(BaseModel):
    name: Name
    issuer: Name
    last4: Last4 | None = None
    credit_limit: PositiveMoney
    current_balance: NonNegMoney = 0
    apr: Rate = 0
    statement_day: DayOfMonth = 1
    due_day: DayOfMonth = 25
    reminder_enabled: bool = True
    notes: ShortText | None = None

    @model_validator(mode="after")
    def within_limit(self):
        if self.current_balance > self.credit_limit:
            raise ValueError("The current balance cannot be higher than the credit limit.")
        return self


class CreditCardUpdate(BaseModel):
    name: Name | None = None
    issuer: Name | None = None
    last4: Last4 | None = None
    credit_limit: PositiveMoney | None = None
    apr: Rate | None = None
    statement_day: DayOfMonth | None = None
    due_day: DayOfMonth | None = None
    reminder_enabled: bool | None = None
    notes: ShortText | None = None


class CreditPaymentCreate(BaseModel):
    amount: PositiveMoney
    date: Date
    account_id: int | None = None
    notes: ShortText | None = None

    _d = field_validator("date")(_check_date)


class CreditPaymentOut(ORMModel):
    id: int
    credit_card_id: int
    account_id: int | None
    account_name: str | None = None
    amount: float
    date: Date
    notes: str | None


# --------------------------------------------------------------------------- debt

LoanType = Literal["student", "personal", "car", "home", "other"]


class LoanCreate(BaseModel):
    name: Name
    loan_type: LoanType
    lender: Name | None = None
    original_amount: PositiveMoney
    current_balance: NonNegMoney
    interest_rate: Rate
    monthly_payment: PositiveMoney
    due_day: DayOfMonth = 1
    start_date: Date
    expected_payoff_date: Date | None = None
    reminder_enabled: bool = True
    notes: ShortText | None = None

    _d = field_validator("start_date", "expected_payoff_date")(_check_date)

    @model_validator(mode="after")
    def consistent(self):
        if self.current_balance > self.original_amount:
            raise ValueError("Remaining balance cannot exceed the original loan amount.")
        if self.expected_payoff_date and self.expected_payoff_date < self.start_date:
            raise ValueError("Expected payoff date must be after the start date.")
        return self


class LoanUpdate(BaseModel):
    name: Name | None = None
    loan_type: LoanType | None = None
    lender: Name | None = None
    original_amount: PositiveMoney | None = None
    interest_rate: Rate | None = None
    monthly_payment: PositiveMoney | None = None
    due_day: DayOfMonth | None = None
    start_date: Date | None = None
    expected_payoff_date: Date | None = None
    reminder_enabled: bool | None = None
    notes: ShortText | None = None

    _d = field_validator("start_date", "expected_payoff_date")(_check_date)


class RepaymentCreate(BaseModel):
    amount: PositiveMoney
    date: Date
    account_id: int | None = None
    notes: ShortText | None = None
    principal_only: bool = False

    _d = field_validator("date")(_check_date)


class RepaymentOut(ORMModel):
    id: int
    loan_id: int
    account_id: int | None
    account_name: str | None = None
    amount: float
    principal_amount: float
    interest_amount: float
    date: Date
    notes: str | None


# --------------------------------------------------------------------------- goals

GoalType = Literal["emergency_fund", "car", "vacation", "education", "house", "personal", "other"]


class GoalCreate(BaseModel):
    name: Name
    goal_type: GoalType = "personal"
    target_amount: PositiveMoney
    current_amount: NonNegMoney = 0
    target_date: Date
    monthly_contribution: NonNegMoney = 0
    description: ShortText | None = None

    _d = field_validator("target_date")(_check_date)


class GoalUpdate(BaseModel):
    name: Name | None = None
    goal_type: GoalType | None = None
    target_amount: PositiveMoney | None = None
    target_date: Date | None = None
    monthly_contribution: NonNegMoney | None = None
    description: ShortText | None = None

    _d = field_validator("target_date")(_check_date)


class ContributionCreate(BaseModel):
    amount: PositiveMoney
    date: Date
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None

    _d = field_validator("date")(_check_date)


class ContributionOut(ORMModel):
    id: int
    goal_id: int
    amount: float
    date: Date
    note: str | None


# --------------------------------------------------------------------------- reminders

class ReminderCreate(BaseModel):
    title: Name
    amount: PositiveMoney | None = None
    frequency: Literal["once", "monthly"] = "monthly"
    due_day: DayOfMonth | None = None
    due_date: Date | None = None
    category_id: int | None = None
    notes: ShortText | None = None

    _d = field_validator("due_date")(_check_date)

    @model_validator(mode="after")
    def schedule(self):
        if self.frequency == "monthly" and not self.due_day:
            raise ValueError("Monthly reminders need a due day (1–31).")
        if self.frequency == "once" and not self.due_date:
            raise ValueError("One-time reminders need a due date.")
        return self


class ReminderUpdate(BaseModel):
    title: Name | None = None
    amount: PositiveMoney | None = None
    frequency: Literal["once", "monthly"] | None = None
    due_day: DayOfMonth | None = None
    due_date: Date | None = None
    is_active: bool | None = None
    notes: ShortText | None = None


class ReminderOut(ORMModel):
    id: int
    title: str
    amount: float | None
    frequency: str
    due_day: int | None
    due_date: Date | None
    paid_through: Date | None
    category_id: int | None
    is_active: bool
    notes: str | None
    next_due_date: Date | None = None


# --------------------------------------------------------------------------- assistant

class ChatRequest(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    conversation_id: int | None = None
