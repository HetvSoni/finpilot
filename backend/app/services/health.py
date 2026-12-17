"""Financial health overview.

The score is an ILLUSTRATIVE DEMO SCORE (0-100), not a credit score or a
professional assessment. Formula (each component scaled linearly, then clamped):

  Savings rate        25 pts   full at >= 20% of income saved, 0 at <= 0%
  Emergency cushion   20 pts   full at >= 6 months of expenses in savings, 0 at 0
  Debt-to-income      20 pts   full at <= 15% of income to debt payments, 0 at >= 50%
  Credit utilization  15 pts   full at <= 10%, 0 at >= 75% (full if no cards)
  Budget adherence    10 pts   share of budget categories within their limit last month
  Goal progress       10 pts   share of active goals that are on track
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CreditCard, FinancialGoal, User
from app.services import analytics, budgets, goals as goals_svc
from app.services.credit import minimum_payment
from app.utils.money import ZERO, add_months, f2, pct

FORMULA = [
    {"component": "Savings rate", "points": 25, "rule": "Full points at 20%+ of income saved; 0 at 0% or below."},
    {"component": "Emergency cushion", "points": 20, "rule": "Full points with 6+ months of expenses in savings accounts."},
    {"component": "Debt-to-income", "points": 20, "rule": "Full points when debt payments are 15% of income or less; 0 at 50%+."},
    {"component": "Credit utilization", "points": 15, "rule": "Full points at 10% or less; 0 at 75%+ (full if no cards)."},
    {"component": "Budget adherence", "points": 10, "rule": "Share of budget categories kept within limit last month."},
    {"component": "Goal progress", "points": 10, "rule": "Share of active savings goals that are on track."},
]


def _scale(value: float, zero_at: float, full_at: float) -> float:
    if full_at == zero_at:
        return 1.0
    t = (value - zero_at) / (full_at - zero_at)
    return max(0.0, min(1.0, t))


def health_overview(db: Session, user: User, today: date | None = None) -> dict:
    today = today or date.today()
    avg = analytics.average_monthly_cashflow(db, user.id, today, 3)
    pos = analytics.balance_totals(db, user.id)
    has_history = avg["months"] > 0
    income, expenses, net = avg["income"], avg["expenses"], avg["net"]

    savings_rate = pct(net, income) if income > 0 else None
    emergency_months = float(pos["savings"] / expenses) if expenses > 0 else None

    cards = list(db.scalars(select(CreditCard).where(CreditCard.user_id == user.id)))
    card_minimums = sum((minimum_payment(c.current_balance) for c in cards), ZERO)
    monthly_debt_payments = pos["loan_monthly_payments"] + card_minimums
    dti = pct(monthly_debt_payments, income) if income > 0 else None
    utilization = pct(pos["card_debt"], pos["card_limit"]) if pos["card_limit"] > 0 else None

    last_month = add_months(date(today.year, today.month, 1), -1)
    b = budgets.get_budget(db, user.id, last_month.year, last_month.month)
    adherence = None
    if b and b.items:
        st = budgets.budget_status(db, user, b, today)
        adherence = pct(sum(1 for i in st["items"] if i["status"] != "exceeded"), len(st["items"]))

    goal_rows = [goals_svc.goal_summary(db, g, today)
                 for g in db.scalars(select(FinancialGoal).where(FinancialGoal.user_id == user.id))]
    active_goals = [g for g in goal_rows if g["status"] != "completed"]
    goals_on_track = pct(sum(1 for g in active_goals if g["status"] == "on_track"), len(active_goals)) if active_goals else None
    goal_progress_avg = (sum(g["progress_percent"] for g in goal_rows) / len(goal_rows)) if goal_rows else None

    components = []

    def add(name, points, frac, available):
        components.append({"component": name, "max_points": points,
                           "points": round(points * frac, 1) if available else None, "available": available})

    add("Savings rate", 25, _scale(savings_rate or 0, 0, 20), savings_rate is not None)
    add("Emergency cushion", 20, _scale(emergency_months or 0, 0, 6), emergency_months is not None)
    add("Debt-to-income", 20, _scale(dti or 0, 50, 15), dti is not None)
    add("Credit utilization", 15, 1.0 if utilization is None else _scale(utilization, 75, 10), True)
    add("Budget adherence", 10, (adherence or 0) / 100, adherence is not None)
    add("Goal progress", 10, (goals_on_track or 0) / 100, goals_on_track is not None)

    avail = [c for c in components if c["available"]]
    max_pts = sum(c["max_points"] for c in avail)
    score = round(sum(c["points"] for c in avail) / max_pts * 100) if (max_pts and has_history) else None
    band = None
    if score is not None:
        band = "Strong" if score >= 80 else "Healthy" if score >= 65 else "Needs attention" if score >= 45 else "At risk"

    def status(value, good, ok, higher_is_better=True):
        if value is None:
            return "unknown"
        if higher_is_better:
            return "good" if value >= good else "fair" if value >= ok else "poor"
        return "good" if value <= good else "fair" if value <= ok else "poor"

    metrics = [
        {
            "key": "income_vs_expenses", "label": "Income vs. expenses",
            "value": f2(net), "display": f"{'+' if net >= 0 else '−'}${abs(net):,.0f}/mo",
            "status": "unknown" if not has_history else ("good" if net > 0 else "poor"),
            "detail": f"Average monthly income ${income:,.0f} vs. expenses ${expenses:,.0f} (last {int(avg['months'])} complete months).",
            "explanation": "If you consistently earn more than you spend, the difference is money you can save, invest in goals, or use to pay down debt.",
        },
        {
            "key": "savings_rate", "label": "Savings rate", "value": savings_rate,
            "display": f"{savings_rate:.1f}%" if savings_rate is not None else "—",
            "status": status(savings_rate, 20, 10),
            "detail": "Share of income left after expenses.",
            "explanation": "Savings rate = (income − expenses) ÷ income. Many planners suggest aiming for 20% or more; even 10% is a solid start.",
        },
        {
            "key": "emergency_months", "label": "Emergency cushion", "value": round(emergency_months, 1) if emergency_months is not None else None,
            "display": f"{emergency_months:.1f} months" if emergency_months is not None else "—",
            "status": status(emergency_months, 6, 3),
            "detail": f"${pos['savings']:,.0f} in savings accounts ÷ ${expenses:,.0f} average monthly expenses.",
            "explanation": "How many months you could cover your expenses from savings if your income stopped. 3–6 months is a common target.",
        },
        {
            "key": "debt_to_income", "label": "Debt-to-income ratio", "value": dti,
            "display": f"{dti:.1f}%" if dti is not None else "—",
            "status": status(dti, 15, 36, higher_is_better=False),
            "detail": f"${monthly_debt_payments:,.0f} in monthly debt payments (loans + card minimums) ÷ ${income:,.0f} income.",
            "explanation": "The share of your monthly income that goes to required debt payments. Lenders generally prefer this below 36%.",
        },
        {
            "key": "credit_utilization", "label": "Credit utilization", "value": utilization,
            "display": f"{utilization:.1f}%" if utilization is not None else "No cards",
            "status": status(utilization, 10, 30, higher_is_better=False) if utilization is not None else "good",
            "detail": f"${pos['card_debt']:,.0f} owed of ${pos['card_limit']:,.0f} total credit limit." if utilization is not None else "No credit cards tracked.",
            "explanation": "The percentage of your available credit you're using. Keeping it under 30% (ideally under 10%) is generally good for credit health.",
        },
        {
            "key": "budget_adherence", "label": "Budget adherence", "value": adherence,
            "display": f"{adherence:.0f}%" if adherence is not None else "No budget",
            "status": status(adherence, 85, 60),
            "detail": "Share of last month's budget categories that stayed within their limit.",
            "explanation": "Sticking to most of your category limits means your plan matches how you actually spend.",
        },
        {
            "key": "goal_progress", "label": "Savings goal progress",
            "value": round(goal_progress_avg, 1) if goal_progress_avg is not None else None,
            "display": f"{goal_progress_avg:.0f}% avg" if goal_progress_avg is not None else "No goals",
            "status": status(goals_on_track, 75, 40) if goals_on_track is not None else "unknown",
            "detail": (f"{sum(1 for g in active_goals if g['status'] == 'on_track')} of {len(active_goals)} active goals on track."
                       if active_goals else "Create a savings goal to track progress."),
            "explanation": "A goal is on track when your planned monthly contribution covers what's needed to reach it by the target date.",
        },
    ]

    tips = []
    if savings_rate is not None and savings_rate < 20:
        tips.append("Look at discretionary categories (dining, shopping, entertainment) on the Budgets page for easy savings.")
    if emergency_months is not None and emergency_months < 3:
        tips.append("Building an emergency fund of at least 3 months of expenses protects you from surprises.")
    if utilization is not None and utilization > 30:
        tips.append("Paying your card balance below 30% of the limit can improve your credit utilization.")
    if dti is not None and dti > 36:
        tips.append("Your debt payments take a large share of income — the Debt page can compare snowball vs. avalanche plans.")
    if goals_on_track is not None and goals_on_track < 100:
        tips.append("Some goals are behind schedule. Consider raising the monthly contribution or extending the target date.")

    return {
        "score": score,
        "band": band,
        "is_illustrative": True,
        "disclaimer": "Illustrative demo score based only on your FinPilot data. It is not a credit score or professional financial advice.",
        "components": components,
        "formula": FORMULA,
        "metrics": metrics,
        "tips": tips,
        "basis": {
            "months_analyzed": int(avg["months"]),
            "average_income": f2(income),
            "average_expenses": f2(expenses),
            "net_worth": f2(pos["net_worth"]),
            "total_debt": f2(pos["total_debt"]),
            "cash": f2(pos["cash"]),
            "monthly_debt_payments": f2(monthly_debt_payments),
        },
    }
