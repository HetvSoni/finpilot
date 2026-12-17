from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import CreditCard, CreditPayment
from app.utils.money import ZERO, add_months, day_in_month, f2, pct


def minimum_payment(balance: Decimal) -> Decimal:
    """Common issuer rule (illustrative): the greater of $25 or 2% of the balance,
    never more than the balance itself."""
    if balance <= 0:
        return ZERO
    return min(balance, max(Decimal("25.00"), (balance * Decimal("0.02")).quantize(Decimal("0.01"))))


def utilization_rating(utilization: float) -> tuple[str, str]:
    if utilization <= 10:
        return "excellent", "Excellent — under 10% is ideal for credit health."
    if utilization <= 30:
        return "good", "Good — keeping utilization below 30% is a common guideline."
    if utilization <= 50:
        return "fair", "Fair — paying the balance down below 30% would help."
    return "high", "High — utilization above 50% can weigh on credit scores."


def next_due_date(due_day: int, today: date) -> date:
    candidate = day_in_month(today.year, today.month, due_day)
    if candidate < today:
        nxt = add_months(date(today.year, today.month, 1), 1)
        candidate = day_in_month(nxt.year, nxt.month, due_day)
    return candidate


def paid_in_month(db: Session, card_id: int, on: date) -> Decimal:
    start = date(on.year, on.month, 1)
    end = day_in_month(on.year, on.month, 31)
    return db.scalar(
        select(func.coalesce(func.sum(CreditPayment.amount), 0)).where(
            CreditPayment.credit_card_id == card_id, CreditPayment.date >= start, CreditPayment.date <= end
        )
    ) or ZERO


def card_summary(db: Session, card: CreditCard, today: date | None = None) -> dict:
    today = today or date.today()
    balance = card.current_balance
    available = card.credit_limit - balance
    util = pct(balance, card.credit_limit)
    rating, note = utilization_rating(util)
    due = next_due_date(card.due_day, today)
    paid_this_cycle = Decimal(paid_in_month(db, card.id, due))
    min_due = minimum_payment(balance)
    return {
        "id": card.id,
        "name": card.name,
        "issuer": card.issuer,
        "last4": card.last4,
        "credit_limit": f2(card.credit_limit),
        "current_balance": f2(balance),
        "available_credit": f2(available),
        "utilization": util,
        "utilization_rating": rating,
        "utilization_note": note,
        "apr": float(card.apr),
        "statement_day": card.statement_day,
        "due_day": card.due_day,
        "next_due_date": due.isoformat(),
        "days_until_due": (due - today).days,
        "minimum_payment": f2(min_due),
        "paid_this_cycle": f2(paid_this_cycle),
        "is_paid_this_cycle": paid_this_cycle >= min_due,
        "monthly_interest_estimate": f2(balance * card.apr / 100 / 12),
        "reminder_enabled": card.reminder_enabled,
        "notes": card.notes,
    }


def simulated_credit_score(db: Session, user_id: int, cards: list[CreditCard], overall_util: float, loans_ok: bool) -> dict:
    """ILLUSTRATIVE ONLY — not from any credit bureau.

    score = 650
            + utilization component (+80 at <=10%, +55 at <=30%, +20 at <=50%, -20 above)
            + payment history component (+5 per recorded card payment, max +40)
            + account mix (+15 if the user tracks both a card and a loan)
    clamped to 300..850.
    """
    payments = db.scalar(select(func.count(CreditPayment.id)).where(CreditPayment.user_id == user_id)) or 0
    if not cards:
        return {"available": False, "message": "Add a credit card to see a simulated score."}
    util_points = 80 if overall_util <= 10 else 55 if overall_util <= 30 else 20 if overall_util <= 50 else -20
    history_points = min(40, payments * 5)
    mix_points = 15 if loans_ok else 0
    score = max(300, min(850, 650 + util_points + history_points + mix_points))
    band = "Excellent" if score >= 800 else "Very good" if score >= 740 else "Good" if score >= 670 else "Fair" if score >= 580 else "Poor"
    return {
        "available": True,
        "score": score,
        "band": band,
        "is_simulated": True,
        "disclaimer": "Simulated demo score calculated from your FinPilot data. It is not a real credit bureau score.",
        "factors": [
            {"name": "Credit utilization", "impact": util_points, "detail": f"{overall_util:.1f}% of your total limit is in use."},
            {"name": "Payment history", "impact": history_points, "detail": f"{payments} card payment(s) recorded in FinPilot."},
            {"name": "Credit mix", "impact": mix_points, "detail": "Tracks both revolving credit and installment loans." if loans_ok else "Only one type of credit is tracked."},
        ],
        "formula": "650 base + utilization (−20 to +80) + payment history (+5 per payment, max +40) + credit mix (+15), clamped to 300–850.",
    }
