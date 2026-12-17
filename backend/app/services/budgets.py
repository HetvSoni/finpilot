from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Budget, TransactionCategory, User
from app.services import analytics
from app.utils.money import ZERO, add_months, f2, month_bounds, pct


def status_for(percent_used: float, threshold: int) -> str:
    if percent_used > 100:
        return "exceeded"
    if percent_used >= threshold:
        return "warning"
    return "healthy"


def get_budget(db: Session, user_id: int, year: int, month: int) -> Budget | None:
    return db.scalar(select(Budget).where(Budget.user_id == user_id, Budget.year == year, Budget.month == month))


def budget_status(db: Session, user: User, budget: Budget, today: date | None = None) -> dict:
    today = today or date.today()
    threshold = user.profile.budget_warning_threshold if user.profile else 80
    start, end = month_bounds(budget.year, budget.month)
    spent_map = analytics.spend_by_category(db, user.id, start, end)
    flow = analytics.cashflow(db, user.id, start, end)

    days_in_month = end.day
    if start <= today <= end:
        elapsed = today.day
    elif today > end:
        elapsed = days_in_month
    else:
        elapsed = 0
    time_pct = round(elapsed / days_in_month * 100, 1)

    items, total_limit, total_spent = [], ZERO, ZERO
    budgeted_ids = set()
    for item in sorted(budget.items, key=lambda i: i.category.name):
        spent = spent_map.get(item.category_id, ZERO)
        used = pct(spent, item.limit_amount)
        budgeted_ids.add(item.category_id)
        total_limit += item.limit_amount
        total_spent += spent
        items.append({
            "id": item.id,
            "category_id": item.category_id,
            "category": item.category.name,
            "color": item.category.color,
            "icon": item.category.icon,
            "limit": f2(item.limit_amount),
            "spent": f2(spent),
            "remaining": f2(item.limit_amount - spent),
            "percent_used": used,
            "status": status_for(used, threshold),
        })

    unbudgeted = []
    if spent_map:
        cats = {c.id: c for c in db.scalars(select(TransactionCategory).where(TransactionCategory.id.in_(
            [cid for cid in spent_map if cid is not None]
        )))}
        for cid, spent in spent_map.items():
            if cid not in budgeted_ids and spent > 0:
                c = cats.get(cid)
                unbudgeted.append({"category_id": cid, "category": c.name if c else "Uncategorized",
                                   "color": c.color if c else "#8a8f98", "spent": f2(spent)})
        unbudgeted.sort(key=lambda x: x["spent"], reverse=True)

    total_used = pct(total_spent, total_limit)
    return {
        "id": budget.id,
        "year": budget.year,
        "month": budget.month,
        "label": f"{calendar.month_name[budget.month]} {budget.year}",
        "name": budget.name,
        "notes": budget.notes,
        "items": items,
        "unbudgeted": unbudgeted,
        "totals": {
            "limit": f2(total_limit),
            "spent": f2(total_spent),
            "remaining": f2(total_limit - total_spent),
            "percent_used": total_used,
            "status": status_for(total_used, threshold),
            "income": f2(flow["income"]),
            "all_expenses": f2(flow["expenses"]),
            "unallocated_income": f2(flow["income"] - total_limit),
        },
        "month_progress_percent": time_pct,
        "warning_threshold": threshold,
        "counts": {
            "healthy": sum(1 for i in items if i["status"] == "healthy"),
            "warning": sum(1 for i in items if i["status"] == "warning"),
            "exceeded": sum(1 for i in items if i["status"] == "exceeded"),
        },
    }


def budget_history(db: Session, user: User, year: int, month: int, months: int = 6) -> list[dict]:
    """Planned vs actual for the budgeted categories over the last N months."""
    ref = date(year, month, 1)
    out = []
    for i in range(months - 1, -1, -1):
        m = add_months(ref, -i)
        b = get_budget(db, user.id, m.year, m.month)
        start, end = month_bounds(m.year, m.month)
        spent_map = analytics.spend_by_category(db, user.id, start, end)
        planned = sum((it.limit_amount for it in b.items), ZERO) if b else ZERO
        actual = (
            sum((spent_map.get(it.category_id, ZERO) for it in b.items), ZERO) if b
            else sum(spent_map.values(), ZERO)
        )
        out.append({"key": f"{m.year}-{m.month:02d}", "label": f"{calendar.month_abbr[m.month]} {str(m.year)[2:]}",
                    "planned": f2(planned), "actual": f2(actual), "has_budget": b is not None})
    return out


def savings_suggestions(db: Session, user: User, today: date | None = None) -> list[dict]:
    """Suggest trimming discretionary categories, based on the last 3 complete months."""
    today = today or date.today()
    first = add_months(date(today.year, today.month, 1), -3)
    last_end = date.fromordinal(date(today.year, today.month, 1).toordinal() - 1)
    spent = analytics.spend_by_category(db, user.id, first, last_end)
    if not spent:
        return []
    cats = {c.id: c for c in db.scalars(select(TransactionCategory).where(TransactionCategory.id.in_(
        [cid for cid in spent if cid is not None]
    )))}
    suggestions = []
    for cid, total in spent.items():
        c = cats.get(cid)
        if not c or not c.is_discretionary:
            continue
        avg = (total / 3).quantize(Decimal("0.01"))
        if avg < 20:
            continue
        cut = (avg * Decimal("0.2")).quantize(Decimal("1"))
        if cut < 5:
            continue
        suggestions.append({
            "category": c.name,
            "average_monthly": f2(avg),
            "suggested_reduction": f2(cut),
            "monthly_savings": f2(cut),
            "annual_savings": f2(cut * 12),
            "message": (
                f"You spend about ${avg:,.0f}/month on {c.name}. Trimming it by ${cut:,.0f} (20%) "
                f"could add ${cut * 12:,.0f} to your savings over a year."
            ),
        })
    suggestions.sort(key=lambda s: s["annual_savings"], reverse=True)
    return suggestions
