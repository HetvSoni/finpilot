"""Centralised cash-flow analytics. Every module (dashboard, budgets, health,
assistant) reads numbers from here so calculations are never duplicated."""
from __future__ import annotations

import calendar
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import BankAccount, CreditCard, Loan, Transaction, TransactionCategory
from app.utils.money import ZERO, add_months, f2, month_bounds, pct

MONTH_ABBR = calendar.month_abbr


@dataclass
class Period:
    start: date
    end: date
    label: str

    def contains_today(self, today: date) -> bool:
        return self.start <= today <= self.end


def period_for(kind: str, ref: date) -> Period:
    if kind == "quarter":
        q = (ref.month - 1) // 3
        start = date(ref.year, q * 3 + 1, 1)
        end = month_bounds(ref.year, q * 3 + 3)[1]
        return Period(start, end, f"Q{q + 1} {ref.year}")
    if kind == "year":
        return Period(date(ref.year, 1, 1), date(ref.year, 12, 31), str(ref.year))
    start, end = month_bounds(ref.year, ref.month)
    return Period(start, end, f"{calendar.month_name[ref.month]} {ref.year}")


def previous_period(kind: str, ref: date) -> Period:
    months = {"month": 1, "quarter": 3, "year": 12}.get(kind, 1)
    return period_for(kind, add_months(date(ref.year, ref.month, 1), -months))


# --------------------------------------------------------------------------- totals

def cashflow(db: Session, user_id: int, start: date, end: date) -> dict[str, Decimal]:
    rows = db.execute(
        select(Transaction.type, func.sum(Transaction.amount))
        .where(
            Transaction.user_id == user_id,
            Transaction.date >= start,
            Transaction.date <= end,
            Transaction.type.in_(("income", "expense")),
        )
        .group_by(Transaction.type)
    ).all()
    totals = {typ: (amount or ZERO) for typ, amount in rows}
    income, expenses = totals.get("income", ZERO), totals.get("expense", ZERO)
    return {"income": income, "expenses": expenses, "net": income - expenses}


def category_breakdown(
    db: Session, user_id: int, start: date, end: date, typ: str = "expense"
) -> list[dict]:
    rows = db.execute(
        select(
            TransactionCategory.id, TransactionCategory.name, TransactionCategory.color,
            TransactionCategory.icon, func.sum(Transaction.amount), func.count(Transaction.id),
        )
        .join(TransactionCategory, Transaction.category_id == TransactionCategory.id, isouter=True)
        .where(
            Transaction.user_id == user_id,
            Transaction.type == typ,
            Transaction.date >= start,
            Transaction.date <= end,
        )
        .group_by(TransactionCategory.id)
    ).all()
    total = sum((r[4] or ZERO for r in rows), ZERO)
    items = [
        {
            "category_id": cid,
            "name": name or "Uncategorized",
            "color": color or "#8a8f98",
            "icon": icon or "circle",
            "amount": f2(amount or ZERO),
            "count": count,
            "percent": pct(amount or ZERO, total),
        }
        for cid, name, color, icon, amount, count in rows
    ]
    items.sort(key=lambda x: x["amount"], reverse=True)
    return items


def spend_by_category(db: Session, user_id: int, start: date, end: date) -> dict[int | None, Decimal]:
    rows = db.execute(
        select(Transaction.category_id, func.sum(Transaction.amount))
        .where(
            Transaction.user_id == user_id,
            Transaction.type == "expense",
            Transaction.date >= start,
            Transaction.date <= end,
        )
        .group_by(Transaction.category_id)
    ).all()
    return {cid: (amount or ZERO) for cid, amount in rows}


def monthly_series(db: Session, user_id: int, end_ref: date, months: int = 6) -> list[dict]:
    first = add_months(date(end_ref.year, end_ref.month, 1), -(months - 1))
    last = month_bounds(end_ref.year, end_ref.month)[1]
    rows = db.execute(
        select(Transaction.date, Transaction.type, Transaction.amount).where(
            Transaction.user_id == user_id,
            Transaction.date >= first,
            Transaction.date <= last,
            Transaction.type.in_(("income", "expense")),
        )
    ).all()
    buckets: dict[tuple[int, int], dict[str, Decimal]] = defaultdict(lambda: {"income": ZERO, "expense": ZERO})
    for d, typ, amount in rows:
        buckets[(d.year, d.month)][typ] += amount
    out = []
    for i in range(months):
        m = add_months(first, i)
        b = buckets[(m.year, m.month)]
        out.append({
            "key": f"{m.year}-{m.month:02d}",
            "label": f"{MONTH_ABBR[m.month]} {str(m.year)[2:]}",
            "income": f2(b["income"]),
            "expenses": f2(b["expense"]),
            "net": f2(b["income"] - b["expense"]),
        })
    return out


def quarterly_series(db: Session, user_id: int, end_ref: date, quarters: int = 4) -> list[dict]:
    monthly = monthly_series(db, user_id, period_for("quarter", end_ref).end, quarters * 3)
    out = []
    for i in range(0, len(monthly), 3):
        chunk = monthly[i:i + 3]
        y, m = map(int, chunk[0]["key"].split("-"))
        inc = sum(c["income"] for c in chunk)
        exp = sum(c["expenses"] for c in chunk)
        out.append({"key": f"{y}-Q{(m - 1) // 3 + 1}", "label": f"Q{(m - 1) // 3 + 1} {str(y)[2:]}",
                    "income": round(inc, 2), "expenses": round(exp, 2), "net": round(inc - exp, 2)})
    return out


def cumulative_daily_spending(db: Session, user_id: int, today: date) -> list[dict]:
    """Cumulative spending by day of month: this month vs last month."""
    cur_start, cur_end = month_bounds(today.year, today.month)
    prev = add_months(cur_start, -1)
    prev_start, prev_end = month_bounds(prev.year, prev.month)
    rows = db.execute(
        select(Transaction.date, Transaction.amount).where(
            Transaction.user_id == user_id,
            Transaction.type == "expense",
            Transaction.date >= prev_start,
            Transaction.date <= cur_end,
        )
    ).all()
    cur_daily: dict[int, Decimal] = defaultdict(lambda: ZERO)
    prev_daily: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for d, amount in rows:
        (cur_daily if d >= cur_start else prev_daily)[d.day] += amount
    out, cur_total, prev_total = [], ZERO, ZERO
    for day in range(1, 32):
        point: dict = {"day": day}
        if day <= prev_end.day:
            prev_total += prev_daily[day]
            point["previous"] = f2(prev_total)
        if day <= cur_end.day and day <= today.day:
            cur_total += cur_daily[day]
            point["current"] = f2(cur_total)
        if "previous" in point or "current" in point:
            out.append(point)
    return out


def average_monthly_cashflow(db: Session, user_id: int, today: date, months: int = 3) -> dict[str, Decimal]:
    """Average of the last N *complete* months (the current partial month is excluded)."""
    first = add_months(date(today.year, today.month, 1), -months)
    last = add_months(date(today.year, today.month, 1), 0)
    last_end = date.fromordinal(last.toordinal() - 1)
    flow = cashflow(db, user_id, first, last_end)
    active = db.scalar(
        select(func.count(func.distinct(func.strftime("%Y-%m", Transaction.date)))).where(
            Transaction.user_id == user_id, Transaction.date >= first, Transaction.date <= last_end,
            Transaction.type.in_(("income", "expense")),
        )
    ) or 0
    n = Decimal(max(1, min(months, active)))
    return {k: (v / n).quantize(Decimal("0.01")) for k, v in flow.items()} | {"months": Decimal(active)}


# --------------------------------------------------------------------------- positions

def balance_totals(db: Session, user_id: int) -> dict[str, Decimal]:
    accounts = list(db.scalars(select(BankAccount).where(BankAccount.user_id == user_id)))
    cards = list(db.scalars(select(CreditCard).where(CreditCard.user_id == user_id)))
    loans = list(db.scalars(select(Loan).where(Loan.user_id == user_id)))
    cash = sum((a.current_balance for a in accounts), ZERO)
    checking = sum((a.current_balance for a in accounts if a.account_type == "checking"), ZERO)
    savings = sum((a.current_balance for a in accounts if a.account_type == "savings"), ZERO)
    card_debt = sum((c.current_balance for c in cards), ZERO)
    card_limit = sum((c.credit_limit for c in cards), ZERO)
    loan_debt = sum((l.current_balance for l in loans), ZERO)
    loan_payments = sum((l.monthly_payment for l in loans if l.current_balance > 0), ZERO)
    return {
        "cash": cash, "checking": checking, "savings": savings,
        "card_debt": card_debt, "card_limit": card_limit,
        "loan_debt": loan_debt, "loan_monthly_payments": loan_payments,
        "total_debt": card_debt + loan_debt,
        "net_worth": cash - card_debt - loan_debt,
        "account_count": Decimal(len(accounts)), "card_count": Decimal(len(cards)), "loan_count": Decimal(len(loans)),
    }
