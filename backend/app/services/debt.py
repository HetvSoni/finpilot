"""Debt calculations: loan summaries, amortization and snowball / avalanche plans.

Assumptions (shown to the user):
  * Interest accrues monthly at APR / 12 on the outstanding balance.
  * Payments are made once per month; no new borrowing; rates stay fixed.
  * Credit cards pay the greater of $25 or 2% of the balance as a minimum.
  * Fees, promotional rates and compounding differences are ignored.
"""
from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import CreditCard, Loan, LoanRepayment, Transaction, User
from app.services import ledger
from app.services.categories import get_category_by_name
from app.services.credit import minimum_payment
from app.utils.money import ZERO, add_months, f2, fmt_money, pct

MAX_MONTHS = 600
ASSUMPTIONS = [
    "Interest accrues monthly at the annual rate (APR) ÷ 12 on the remaining balance.",
    "One payment per month, fixed interest rates, and no new borrowing.",
    "Credit cards are paid at their minimum (the greater of $25 or 2% of the balance) unless targeted.",
    "When a debt is paid off, its payment rolls over to the next target debt.",
    "Fees, promotional rates and penalty interest are not included. Results are estimates, not guarantees.",
]


def r2(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def recalc_loan(db: Session, loan: Loan) -> None:
    db.flush()
    principal = db.scalar(
        select(func.sum(LoanRepayment.principal_amount)).where(LoanRepayment.loan_id == loan.id)
    ) or ZERO
    loan.current_balance = max(ZERO, loan.opening_balance - principal)


def amortize(balance: Decimal, apr: Decimal, payment: Decimal) -> dict:
    """Months to payoff and total interest for a single fixed-payment debt."""
    rate = apr / 100 / 12
    months, interest_total, bal = 0, ZERO, balance
    if bal <= 0:
        return {"months": 0, "total_interest": ZERO, "payable": True}
    if payment <= r2(bal * rate):
        return {"months": None, "total_interest": None, "payable": False}
    while bal > 0 and months < MAX_MONTHS:
        interest = r2(bal * rate)
        interest_total += interest
        bal = bal + interest - payment
        months += 1
    return {"months": months, "total_interest": r2(interest_total), "payable": True}


def loan_summary(db: Session, loan: Loan, today: date | None = None) -> dict:
    today = today or date.today()
    am = amortize(loan.current_balance, loan.interest_rate, loan.monthly_payment)
    payoff = add_months(today, am["months"]) if am["months"] is not None else None
    paid_off = loan.original_amount - loan.current_balance
    last = db.scalar(
        select(LoanRepayment).where(LoanRepayment.loan_id == loan.id).order_by(LoanRepayment.date.desc()).limit(1)
    )
    from app.services.credit import next_due_date

    next_due = next_due_date(loan.due_day, today) if loan.current_balance > 0 else None
    return {
        "id": loan.id,
        "name": loan.name,
        "loan_type": loan.loan_type,
        "lender": loan.lender,
        "original_amount": f2(loan.original_amount),
        "opening_balance": f2(loan.opening_balance),
        "current_balance": f2(loan.current_balance),
        "interest_rate": float(loan.interest_rate),
        "monthly_payment": f2(loan.monthly_payment),
        "due_day": loan.due_day,
        "next_due_date": next_due.isoformat() if next_due else None,
        "start_date": loan.start_date.isoformat(),
        "expected_payoff_date": loan.expected_payoff_date.isoformat() if loan.expected_payoff_date else None,
        "estimated_payoff_date": payoff.isoformat() if payoff else None,
        "months_remaining": am["months"],
        "projected_interest": f2(am["total_interest"]) if am["total_interest"] is not None else None,
        "payment_covers_interest": am["payable"],
        "monthly_interest_now": f2(r2(loan.current_balance * loan.interest_rate / 100 / 12)),
        "progress_percent": pct(paid_off, loan.original_amount),
        "amount_paid_off": f2(paid_off),
        "last_payment_date": last.date.isoformat() if last else None,
        "reminder_enabled": loan.reminder_enabled,
        "notes": loan.notes,
        "is_paid_off": loan.current_balance <= 0,
    }


def record_repayment(
    db: Session, user: User, loan: Loan, amount: Decimal, on: date,
    account_id: int | None, notes: str | None = None, principal_only: bool = False,
) -> LoanRepayment:
    if loan.current_balance <= 0:
        raise HTTPException(status_code=422, detail="This loan is already paid off.")
    interest = ZERO if principal_only else min(amount, r2(loan.current_balance * loan.interest_rate / 100 / 12))
    principal = amount - interest
    if principal > loan.current_balance:
        raise HTTPException(
            status_code=422,
            detail=f"Payment is larger than the remaining balance plus this month's interest "
                   f"({fmt_money(loan.current_balance + interest)}).",
        )
    rep = LoanRepayment(
        user_id=user.id, loan_id=loan.id, account_id=account_id, amount=amount,
        principal_amount=principal, interest_amount=interest, date=on, notes=notes,
    )
    db.add(rep)
    if account_id:
        cat = get_category_by_name(db, "Debt Payments")
        tx = ledger.create_transaction(db, user, {
            "account_id": account_id, "credit_card_id": None, "category_id": cat.id if cat else None,
            "type": "expense", "amount": amount, "description": f"{loan.name} payment", "date": on,
            "notes": notes, "payment_method": "bank_transfer", "is_recurring": False, "recurrence": None,
            "is_pending": False,
        }, source="loan_repayment")
        db.flush()
        rep.transaction_id = tx.id
    recalc_loan(db, loan)
    return rep


def delete_repayment(db: Session, rep: LoanRepayment) -> None:
    loan = db.get(Loan, rep.loan_id)
    if rep.transaction_id:
        tx = db.get(Transaction, rep.transaction_id)
        if tx:
            account_id = tx.account_id
            db.delete(tx)
            ledger.recalc_account(db, account_id)
    db.delete(rep)
    if loan:
        recalc_loan(db, loan)


# --------------------------------------------------------------------------- payoff planning

def _debts_for_plan(loans: list[Loan], cards: list[CreditCard]) -> list[dict]:
    debts = []
    for l in loans:
        if l.current_balance > 0:
            debts.append({"id": f"loan-{l.id}", "name": l.name, "kind": "loan", "balance": l.current_balance,
                          "apr": l.interest_rate, "min": l.monthly_payment})
    for c in cards:
        if c.current_balance > 0:
            debts.append({"id": f"card-{c.id}", "name": c.name, "kind": "credit_card", "balance": c.current_balance,
                          "apr": c.apr, "min": minimum_payment(c.current_balance)})
    return debts


def simulate(debts: list[dict], strategy: str, extra: Decimal, today: date) -> dict:
    """Month-by-month simulation. Total budget = sum of minimums + extra; the budget
    stays constant so freed-up payments roll over to the next target."""
    state = [dict(d) for d in debts]
    budget = sum((d["min"] for d in state), ZERO) + extra
    months, total_interest = 0, ZERO
    payoff_month: dict[str, int] = {}
    timeline = [{"month": 0, "label": today.strftime("%b %y"), "balance": f2(sum((d["balance"] for d in state), ZERO))}]

    def order(ds):
        active = [d for d in ds if d["balance"] > 0]
        if strategy == "snowball":
            return sorted(active, key=lambda d: (d["balance"], -d["apr"]))
        if strategy == "avalanche":
            return sorted(active, key=lambda d: (-d["apr"], d["balance"]))
        return active

    while any(d["balance"] > 0 for d in state) and months < MAX_MONTHS:
        months += 1
        for d in state:
            if d["balance"] > 0:
                interest = r2(d["balance"] * d["apr"] / 100 / 12)
                d["balance"] += interest
                total_interest += interest
        remaining = budget if strategy != "minimum" else sum((d["min"] for d in state if d["balance"] > 0), ZERO)
        # pay minimums first
        for d in state:
            if d["balance"] > 0:
                pay = min(d["balance"], d["min"], remaining)
                d["balance"] -= pay
                remaining -= pay
        # then the extra goes to the target(s)
        if strategy != "minimum":
            for d in order(state):
                if remaining <= 0:
                    break
                pay = min(d["balance"], remaining)
                d["balance"] -= pay
                remaining -= pay
        for d in state:
            if d["balance"] <= 0 and d["id"] not in payoff_month:
                d["balance"] = ZERO
                payoff_month[d["id"]] = months
        if months % 3 == 0 or not any(d["balance"] > 0 for d in state):
            timeline.append({"month": months, "label": add_months(today, months).strftime("%b %y"),
                             "balance": f2(sum((d["balance"] for d in state), ZERO))})

    finished = not any(d["balance"] > 0 for d in state)
    ordered_ids = sorted(payoff_month, key=lambda k: payoff_month[k])
    names = {d["id"]: d["name"] for d in debts}
    return {
        "strategy": strategy,
        "monthly_budget": f2(budget),
        "months_to_debt_free": months if finished else None,
        "debt_free_date": add_months(today, months).isoformat() if finished else None,
        "total_interest": f2(total_interest),
        "payoff_order": [
            {"id": i, "name": names[i], "month": payoff_month[i], "date": add_months(today, payoff_month[i]).isoformat()}
            for i in ordered_ids
        ],
        "timeline": timeline,
        "completed": finished,
    }


def repayment_plan(db: Session, user: User, extra: Decimal, today: date | None = None) -> dict:
    today = today or date.today()
    loans = list(db.scalars(select(Loan).where(Loan.user_id == user.id)))
    cards = list(db.scalars(select(CreditCard).where(CreditCard.user_id == user.id)))
    debts = _debts_for_plan(loans, cards)
    if not debts:
        return {"debts": [], "plans": {}, "assumptions": ASSUMPTIONS, "extra_payment": f2(extra)}
    plans = {s: simulate(debts, s, extra, today) for s in ("minimum", "snowball", "avalanche")}
    base = plans["minimum"]
    for s in ("snowball", "avalanche"):
        p = plans[s]
        p["interest_saved_vs_minimum"] = f2(Decimal(str(base["total_interest"])) - Decimal(str(p["total_interest"])))
        if base["months_to_debt_free"] and p["months_to_debt_free"]:
            p["months_saved_vs_minimum"] = base["months_to_debt_free"] - p["months_to_debt_free"]
    better = "avalanche" if plans["avalanche"]["total_interest"] <= plans["snowball"]["total_interest"] else "snowball"
    return {
        "extra_payment": f2(extra),
        "debts": [{"id": d["id"], "name": d["name"], "kind": d["kind"], "balance": f2(d["balance"]),
                   "apr": float(d["apr"]), "minimum_payment": f2(d["min"])} for d in debts],
        "plans": plans,
        "recommendation": better,
        "explanations": {
            "snowball": "Debt snowball: pay minimums on everything, then put every extra dollar toward the "
                        "smallest balance first. Quick wins keep you motivated.",
            "avalanche": "Debt avalanche: pay minimums on everything, then put every extra dollar toward the "
                         "highest interest rate first. This usually costs the least interest overall.",
            "minimum": "Minimum payments only: the baseline, with no extra money directed at debt.",
        },
        "assumptions": ASSUMPTIONS,
    }
