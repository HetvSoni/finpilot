"""Dashboard, financial health, notifications and payment reminders."""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.transactions import serialize
from app.core.deps import get_current_user, get_owned
from app.database.session import get_db
from app.models import FinancialGoal, FinancialInsight, PaymentReminder, Transaction, User
from app.schemas.common import Message
from app.schemas.finance import ReminderCreate, ReminderOut, ReminderUpdate
from app.services import analytics, budgets, goals as goals_svc, health, insights
from app.services.reminders import mark_reminder_paid, next_reminder_date, upcoming_payments
from app.utils.money import f2, pct

dashboard_router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])
health_router = APIRouter(prefix="/api/financial-health", tags=["Financial health"])
notifications_router = APIRouter(prefix="/api/notifications", tags=["Notifications"])
reminders_router = APIRouter(prefix="/api/reminders", tags=["Payment reminders"])


@dashboard_router.get("")
def dashboard(period: Literal["month", "quarter", "year"] = "month",
              user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Every figure is computed from the user's records at request time."""
    today = date.today()
    p = analytics.period_for(period, today)
    prev = analytics.previous_period(period, today)
    flow = analytics.cashflow(db, user.id, p.start, p.end)
    prev_end = prev.end
    if p.contains_today(today):  # compare like-for-like (same elapsed days)
        elapsed = (today - p.start).days
        prev_end = min(prev.end, date.fromordinal(prev.start.toordinal() + elapsed))
    prev_flow = analytics.cashflow(db, user.id, prev.start, prev_end)
    pos = analytics.balance_totals(db, user.id)

    budget = budgets.get_budget(db, user.id, today.year, today.month)
    budget_block = None
    if budget:
        st = budgets.budget_status(db, user, budget, today)
        budget_block = {"totals": st["totals"], "items": sorted(st["items"], key=lambda i: -i["percent_used"])[:6],
                        "counts": st["counts"], "label": st["label"], "month_progress_percent": st["month_progress_percent"]}

    goal_rows = [goals_svc.goal_summary(db, g, today)
                 for g in db.scalars(select(FinancialGoal).where(FinancialGoal.user_id == user.id).order_by(FinancialGoal.target_date))]
    saved = sum(g["current_amount"] for g in goal_rows)
    target = sum(g["target_amount"] for g in goal_rows)

    recent = list(db.scalars(select(Transaction).where(Transaction.user_id == user.id)
                             .order_by(Transaction.date.desc(), Transaction.id.desc()).limit(8)).unique())

    if period == "month":
        series = analytics.monthly_series(db, user.id, today, 6)
    elif period == "quarter":
        series = analytics.quarterly_series(db, user.id, today, 4)
    else:
        series = analytics.monthly_series(db, user.id, date(today.year, 12, 1), 12)

    insights.refresh_notifications(db, user, today)
    db.commit()
    top_insights = list(db.scalars(select(FinancialInsight).where(
        FinancialInsight.user_id == user.id, FinancialInsight.is_active.is_(True))
        .order_by(FinancialInsight.created_at.desc()).limit(20)))
    sev_rank = {"critical": 0, "warning": 1, "info": 2, "success": 3}
    top_insights.sort(key=lambda i: sev_rank.get(i.severity, 9))

    def change(cur, before):
        return pct(cur - before, before) if before else None

    return {
        "period": {"kind": period, "label": p.label, "start": p.start.isoformat(), "end": p.end.isoformat(),
                   "compare_label": f"vs. same point in {prev.label}" if p.contains_today(today) else f"vs. {prev.label}"},
        "summary": {
            "total_balance": f2(pos["cash"]),
            "checking": f2(pos["checking"]),
            "savings_balance": f2(pos["savings"]),
            "income": f2(flow["income"]),
            "expenses": f2(flow["expenses"]),
            "net_savings": f2(flow["net"]),
            "savings_rate": pct(flow["net"], flow["income"]) if flow["income"] > 0 else None,
            "income_change": change(flow["income"], prev_flow["income"]),
            "expenses_change": change(flow["expenses"], prev_flow["expenses"]),
            "total_debt": f2(pos["total_debt"]),
            "loan_debt": f2(pos["loan_debt"]),
            "credit_card_balance": f2(pos["card_debt"]),
            "credit_limit": f2(pos["card_limit"]),
            "credit_utilization": pct(pos["card_debt"], pos["card_limit"]) if pos["card_limit"] else None,
            "net_worth": f2(pos["net_worth"]),
        },
        "series": series,
        "spending_trend": analytics.cumulative_daily_spending(db, user.id, today),
        "spending_breakdown": analytics.category_breakdown(db, user.id, p.start, p.end),
        "budget": budget_block,
        "goals": {"items": goal_rows[:4], "saved": f2(saved), "target": f2(target),
                  "progress_percent": round(saved / target * 100, 1) if target else 0.0, "count": len(goal_rows)},
        "recent_transactions": serialize(db, user.id, recent),
        "upcoming_payments": upcoming_payments(db, user.id, today, days=30)[:6],
        "insights": [{"id": i.id, "title": i.title, "message": i.message, "severity": i.severity, "link": i.link, "kind": i.kind}
                     for i in top_insights[:5]],
        "is_empty": pos["account_count"] == 0 and pos["card_count"] == 0 and pos["loan_count"] == 0,
    }


@health_router.get("")
def financial_health(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return health.health_overview(db, user)


# --------------------------------------------------------------------------- notifications

@notifications_router.get("")
def list_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    insights.refresh_notifications(db, user)
    db.commit()
    rows = list(db.scalars(select(FinancialInsight).where(
        FinancialInsight.user_id == user.id, FinancialInsight.is_active.is_(True)).order_by(FinancialInsight.created_at.desc())))
    sev_rank = {"critical": 0, "warning": 1, "info": 2, "success": 3}
    rows.sort(key=lambda i: (i.is_read, sev_rank.get(i.severity, 9)))
    return {
        "unread": sum(1 for r in rows if not r.is_read),
        "items": [{"id": r.id, "kind": r.kind, "severity": r.severity, "title": r.title, "message": r.message,
                   "link": r.link, "is_read": r.is_read, "created_at": r.created_at.isoformat()} for r in rows],
    }


@notifications_router.post("/{notification_id}/read", response_model=Message)
def mark_read(notification_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = get_owned(db, FinancialInsight, notification_id, user, "Notification")
    n.is_read = True
    db.commit()
    return Message(message="Marked as read.")


@notifications_router.post("/read-all", response_model=Message)
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(update(FinancialInsight).where(FinancialInsight.user_id == user.id).values(is_read=True))
    db.commit()
    return Message(message="All notifications marked as read.")


# --------------------------------------------------------------------------- reminders

def _rem_out(r: PaymentReminder) -> ReminderOut:
    o = ReminderOut.model_validate(r)
    o.next_due_date = next_reminder_date(r, date.today()) if r.is_active else None
    return o


@reminders_router.get("/upcoming")
def upcoming(days: int = Query(30, ge=1, le=90), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Custom reminders plus credit card and loan due dates."""
    return upcoming_payments(db, user.id, date.today(), days=days)


@reminders_router.get("", response_model=list[ReminderOut])
def list_reminders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [_rem_out(r) for r in db.scalars(select(PaymentReminder).where(PaymentReminder.user_id == user.id).order_by(PaymentReminder.title))]


@reminders_router.post("", response_model=ReminderOut, status_code=201)
def create_reminder(body: ReminderCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = PaymentReminder(user_id=user.id, **body.model_dump())
    db.add(r)
    db.commit()
    return _rem_out(r)


@reminders_router.patch("/{reminder_id}", response_model=ReminderOut)
def update_reminder(reminder_id: int, body: ReminderUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = get_owned(db, PaymentReminder, reminder_id, user, "Reminder")
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is None and k not in ("notes", "amount"):
            continue
        setattr(r, k, v)
    db.commit()
    return _rem_out(r)


@reminders_router.post("/{reminder_id}/paid", response_model=ReminderOut)
def reminder_paid(reminder_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Mark the next occurrence as paid (does not create a transaction or move money)."""
    r = get_owned(db, PaymentReminder, reminder_id, user, "Reminder")
    mark_reminder_paid(r)
    db.commit()
    return _rem_out(r)


@reminders_router.delete("/{reminder_id}", response_model=Message)
def delete_reminder(reminder_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = get_owned(db, PaymentReminder, reminder_id, user, "Reminder")
    db.delete(r)
    db.commit()
    return Message(message="Reminder deleted.")
