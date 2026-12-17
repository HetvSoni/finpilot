from __future__ import annotations

import math
from datetime import date
from decimal import ROUND_CEILING, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import FinancialGoal, GoalContribution
from app.services import analytics
from app.utils.money import ZERO, add_months, f2, months_between, pct


def recalc_goal(db: Session, goal: FinancialGoal) -> None:
    db.flush()
    total = db.scalar(select(func.sum(GoalContribution.amount)).where(GoalContribution.goal_id == goal.id)) or ZERO
    goal.current_amount = goal.initial_amount + total


def months_left(target: date, today: date) -> int:
    """Whole months available to save before the target date (minimum 1)."""
    return max(1, months_between(today, target))


def required_monthly(remaining: Decimal, months: int) -> Decimal:
    if remaining <= 0:
        return ZERO
    return (remaining / months).quantize(Decimal("0.01"), rounding=ROUND_CEILING)


def goal_summary(db: Session, goal: FinancialGoal, today: date | None = None) -> dict:
    today = today or date.today()
    remaining = max(ZERO, goal.target_amount - goal.current_amount)
    past_due = goal.target_date < today
    months = 0 if past_due else months_left(goal.target_date, today)
    required = remaining if past_due else required_monthly(remaining, months)
    completed = remaining <= 0
    est = None
    if completed:
        status = "completed"
    elif goal.monthly_contribution > 0:
        need = math.ceil(remaining / goal.monthly_contribution)
        est = add_months(today, need)
        status = "on_track" if (not past_due and goal.monthly_contribution >= required) else "behind"
    else:
        status = "no_plan"
    last = db.scalar(select(func.max(GoalContribution.date)).where(GoalContribution.goal_id == goal.id))
    contributed_this_month = db.scalar(
        select(func.sum(GoalContribution.amount)).where(
            GoalContribution.goal_id == goal.id,
            GoalContribution.date >= date(today.year, today.month, 1),
        )
    ) or ZERO
    return {
        "id": goal.id,
        "name": goal.name,
        "goal_type": goal.goal_type,
        "description": goal.description,
        "target_amount": f2(goal.target_amount),
        "initial_amount": f2(goal.initial_amount),
        "current_amount": f2(goal.current_amount),
        "remaining_amount": f2(remaining),
        "progress_percent": min(100.0, pct(goal.current_amount, goal.target_amount)),
        "target_date": goal.target_date.isoformat(),
        "months_remaining": months,
        "monthly_contribution": f2(goal.monthly_contribution),
        "required_monthly": f2(required),
        "monthly_gap": f2(max(ZERO, required - goal.monthly_contribution)),
        "estimated_completion_date": est.isoformat() if est else (today.isoformat() if completed else None),
        "status": status,
        "is_past_due": past_due and not completed,
        "last_contribution_date": last.isoformat() if last else None,
        "contributed_this_month": f2(contributed_this_month),
    }


def affordability(db: Session, user_id: int, goals: list[FinancialGoal], today: date | None = None) -> dict:
    """Compare what the goals need each month with the user's recent average surplus."""
    today = today or date.today()
    avg = analytics.average_monthly_cashflow(db, user_id, today, 3)
    summaries = [goal_summary(db, g, today) for g in goals]
    active = [s for s in summaries if s["status"] != "completed"]
    required = sum(Decimal(str(s["required_monthly"])) for s in active)
    planned = sum(Decimal(str(s["monthly_contribution"])) for s in active)
    surplus = avg["net"]
    if avg["months"] == 0:
        verdict, message = "unknown", "Add a few months of income and expenses so FinPilot can compare your goals with your cash flow."
    elif surplus <= 0:
        verdict = "shortfall"
        message = (f"On average your expenses exceeded income by ${-surplus:,.0f}/month recently, so there is no "
                   "monthly surplus to fund goals. Reducing spending is the first step.")
    elif required <= surplus:
        verdict = "affordable"
        message = (f"Your goals need ${required:,.0f}/month in total and you've averaged a ${surplus:,.0f}/month "
                   "surplus over the last 3 months, so your targets look achievable.")
    else:
        verdict = "stretch"
        message = (f"Your goals need ${required:,.0f}/month but your recent average surplus is ${surplus:,.0f}/month. "
                   "Consider extending a deadline or lowering a target.")
    return {
        "average_income": f2(avg["income"]),
        "average_expenses": f2(avg["expenses"]),
        "average_surplus": f2(surplus),
        "required_monthly_total": f2(required),
        "planned_monthly_total": f2(planned),
        "verdict": verdict,
        "message": message,
        "months_analyzed": int(avg["months"]),
    }
