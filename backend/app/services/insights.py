"""Generates alerts & insights (budget warnings, due payments, utilization, goals,
spending changes) and stores them as notifications. Each insight has a stable
key, so regenerating never creates duplicates and read status is preserved."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from app.models import CreditCard, FinancialGoal, FinancialInsight, User
from app.services import analytics, budgets, goals as goals_svc
from app.services.reminders import upcoming_payments
from app.utils.money import ZERO, add_months, month_bounds, pct


def compute_insights(db: Session, user: User, today: date | None = None) -> list[dict]:
    today = today or date.today()
    profile = user.profile
    ym = f"{today.year}-{today.month:02d}"
    out: list[dict] = []

    # Budgets
    if not profile or profile.notify_budget_alerts:
        b = budgets.get_budget(db, user.id, today.year, today.month)
        if b:
            st = budgets.budget_status(db, user, b, today)
            for item in st["items"]:
                if item["status"] == "exceeded":
                    over = -item["remaining"]
                    out.append({"key": f"budget-exceeded-{item['category_id']}-{ym}", "kind": "budget_exceeded",
                                "severity": "critical", "title": f"{item['category']} budget exceeded",
                                "message": f"You have exceeded your {item['category']} budget by ${over:,.2f} this month.",
                                "link": "/budgets"})
                elif item["status"] == "warning":
                    out.append({"key": f"budget-warning-{item['category_id']}-{ym}", "kind": "budget_warning",
                                "severity": "warning", "title": f"{item['category']} budget almost used",
                                "message": f"You have only ${item['remaining']:,.2f} remaining in your {item['category']} budget this month ({item['percent_used']:.0f}% used).",
                                "link": "/budgets"})

    # Upcoming payments
    if not profile or profile.notify_payment_reminders:
        days = profile.reminder_days_before if profile else 7
        for p in upcoming_payments(db, user.id, today, days=days):
            if p["status"] == "paid":
                continue
            amount = f" of ${p['amount']:,.2f}" if p.get("amount") is not None else ""
            when = "today" if p["days_until"] == 0 else ("overdue" if p["days_until"] < 0 else f"in {p['days_until']} day{'s' if p['days_until'] != 1 else ''}")
            out.append({"key": f"payment-{p['key']}-{p['due_date']}", "kind": "payment_due",
                        "severity": "warning" if p["days_until"] <= 3 else "info",
                        "title": f"{p['title']} due {when}",
                        "message": f"{p['title']}{amount} is due on {date.fromisoformat(p['due_date']):%b} {date.fromisoformat(p['due_date']).day}.",
                        "link": p["link"]})

    # Credit utilization
    for card in db.scalars(select(CreditCard).where(CreditCard.user_id == user.id)):
        util = pct(card.current_balance, card.credit_limit)
        if util > 30:
            out.append({"key": f"util-{card.id}-{ym}", "kind": "high_utilization", "severity": "warning",
                        "title": f"High utilization on {card.name}",
                        "message": f"{card.name} is at {util:.0f}% utilization. Keeping it under 30% is generally better for credit health.",
                        "link": "/credit"})

    # Goals behind
    for g in db.scalars(select(FinancialGoal).where(FinancialGoal.user_id == user.id)):
        s = goals_svc.goal_summary(db, g, today)
        if s["status"] == "behind":
            out.append({"key": f"goal-behind-{g.id}-{ym}", "kind": "goal_behind", "severity": "info",
                        "title": f"{g.name} is behind schedule",
                        "message": f"To reach {g.name} by {date.fromisoformat(s['target_date']).strftime('%b %Y')}, you need about ${s['required_monthly']:,.0f}/month; your plan is ${s['monthly_contribution']:,.0f}/month.",
                        "link": "/goals"})
        elif s["status"] == "completed":
            out.append({"key": f"goal-done-{g.id}", "kind": "goal_completed", "severity": "success",
                        "title": f"Goal reached: {g.name}", "message": f"Congratulations — you've reached your {g.name} target!",
                        "link": "/goals"})

    # Spending change vs. last month (same number of days, to compare fairly)
    if today.day >= 5:
        cur_start = date(today.year, today.month, 1)
        prev = add_months(cur_start, -1)
        prev_start, prev_end = month_bounds(prev.year, prev.month)
        prev_cut = date(prev.year, prev.month, min(today.day, prev_end.day))
        cur = analytics.cashflow(db, user.id, cur_start, today)["expenses"]
        before = analytics.cashflow(db, user.id, prev_start, prev_cut)["expenses"]
        if before > 0:
            change = pct(cur - before, before)
            if change >= 25:
                out.append({"key": f"spend-up-{ym}", "kind": "spending_spike", "severity": "warning",
                            "title": "Spending is up this month",
                            "message": f"You've spent {change:.0f}% more so far this month than by the same day last month.",
                            "link": "/transactions"})
            elif change <= -15:
                out.append({"key": f"spend-down-{ym}", "kind": "spending_drop", "severity": "success",
                            "title": "Spending is down this month",
                            "message": f"You've spent {abs(change):.0f}% less so far this month than by the same day last month. Nice work!",
                            "link": "/transactions"})
    return out


def refresh_notifications(db: Session, user: User, today: date | None = None) -> None:
    insert = postgresql.insert if db.get_bind().dialect.name == "postgresql" else sqlite.insert
    computed = {i["key"]: i for i in compute_insights(db, user, today)}
    existing = {n.key: n for n in db.scalars(select(FinancialInsight).where(FinancialInsight.user_id == user.id))}
    for key, data in computed.items():
        n = existing.get(key)
        if n is None:
            # Pages load in parallel, so another request may insert the same alert first: skip it, don't fail.
            db.execute(insert(FinancialInsight).values(user_id=user.id, is_active=True, **data)
                       .on_conflict_do_nothing(index_elements=["user_id", "key"]))
        else:
            n.title, n.message, n.severity, n.link = data["title"], data["message"], data["severity"], data["link"]
            n.is_active = True
    for key, n in existing.items():
        if key not in computed:
            n.is_active = False
    db.flush()
