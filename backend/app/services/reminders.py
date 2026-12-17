"""Upcoming payments: combines custom bill reminders with credit-card and loan due
dates so every module shows the same list."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import CreditCard, Loan, LoanRepayment, PaymentReminder
from app.services.credit import minimum_payment, next_due_date, paid_in_month
from app.utils.money import add_months, day_in_month, f2


def next_reminder_date(rem: PaymentReminder, today: date) -> date | None:
    if rem.frequency == "once":
        if rem.due_date is None or (rem.paid_through and rem.paid_through >= rem.due_date):
            return None
        return rem.due_date
    if not rem.due_day:
        return None
    floor = today
    if rem.paid_through and rem.paid_through >= today:
        floor = rem.paid_through + timedelta(days=1)
    candidate = day_in_month(floor.year, floor.month, rem.due_day)
    if candidate < floor:
        nxt = add_months(date(floor.year, floor.month, 1), 1)
        candidate = day_in_month(nxt.year, nxt.month, rem.due_day)
    return candidate


def _loan_paid_in_month(db: Session, loan_id: int, on: date) -> bool:
    start = date(on.year, on.month, 1)
    end = day_in_month(on.year, on.month, 31)
    count = db.scalar(select(func.count(LoanRepayment.id)).where(
        LoanRepayment.loan_id == loan_id, LoanRepayment.date >= start, LoanRepayment.date <= end))
    return bool(count)


def upcoming_payments(db: Session, user_id: int, today: date | None = None, days: int = 30,
                      include_overdue: bool = True) -> list[dict]:
    today = today or date.today()
    horizon = today + timedelta(days=days)
    items: list[dict] = []

    for rem in db.scalars(select(PaymentReminder).where(PaymentReminder.user_id == user_id, PaymentReminder.is_active.is_(True))):
        due = next_reminder_date(rem, today)
        if due is None:
            continue
        overdue = due < today
        if due > horizon or (overdue and not include_overdue):
            continue
        items.append({
            "key": f"reminder-{rem.id}", "source": "reminder", "source_id": rem.id, "title": rem.title,
            "amount": f2(rem.amount) if rem.amount is not None else None, "due_date": due.isoformat(),
            "days_until": (due - today).days, "status": "overdue" if overdue else "upcoming",
            "link": "/settings#reminders",
        })

    for card in db.scalars(select(CreditCard).where(CreditCard.user_id == user_id, CreditCard.reminder_enabled.is_(True))):
        if card.current_balance <= 0:
            continue
        due = next_due_date(card.due_day, today)
        if due > horizon:
            continue
        min_due = minimum_payment(card.current_balance)
        paid = paid_in_month(db, card.id, due)
        items.append({
            "key": f"card-{card.id}-{due.isoformat()}", "source": "credit_card", "source_id": card.id,
            "title": f"{card.name} payment", "amount": f2(min_due), "full_balance": f2(card.current_balance),
            "due_date": due.isoformat(), "days_until": (due - today).days,
            "status": "paid" if paid >= min_due else "upcoming", "link": "/credit",
        })

    for loan in db.scalars(select(Loan).where(Loan.user_id == user_id, Loan.reminder_enabled.is_(True))):
        if loan.current_balance <= 0:
            continue
        due = next_due_date(loan.due_day, today)
        if due > horizon:
            continue
        items.append({
            "key": f"loan-{loan.id}-{due.isoformat()}", "source": "loan", "source_id": loan.id,
            "title": f"{loan.name} payment", "amount": f2(min(loan.monthly_payment, loan.current_balance)),
            "due_date": due.isoformat(), "days_until": (due - today).days,
            "status": "paid" if _loan_paid_in_month(db, loan.id, due) else "upcoming", "link": "/debt",
        })

    items.sort(key=lambda i: (i["due_date"], i["title"]))
    return items


def mark_reminder_paid(rem: PaymentReminder, today: date | None = None) -> None:
    today = today or date.today()
    due = next_reminder_date(rem, today)
    if due is not None:
        rem.paid_through = due
