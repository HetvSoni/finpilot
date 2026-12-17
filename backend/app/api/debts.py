from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_owned
from app.database.session import get_db
from app.models import BankAccount, Loan, LoanRepayment, User
from app.schemas.common import Message
from app.schemas.finance import LoanCreate, LoanUpdate, RepaymentCreate, RepaymentOut
from app.services import analytics, debt as debt_svc
from app.utils.money import f2

router = APIRouter(prefix="/api/debts", tags=["Debt management"])


@router.get("")
def list_loans(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    loans = list(db.scalars(select(Loan).where(Loan.user_id == user.id).order_by(Loan.current_balance.desc())))
    summaries = [debt_svc.loan_summary(db, l) for l in loans]
    pos = analytics.balance_totals(db, user.id)
    original = sum((l.original_amount for l in loans), Decimal(0))
    paid = original - pos["loan_debt"]
    payoff_dates = [s["estimated_payoff_date"] for s in summaries if s["estimated_payoff_date"]]
    return {
        "loans": summaries,
        "totals": {
            "loan_balance": f2(pos["loan_debt"]),
            "credit_card_balance": f2(pos["card_debt"]),
            "total_debt": f2(pos["total_debt"]),
            "monthly_payments": f2(pos["loan_monthly_payments"]),
            "original_total": f2(original),
            "paid_off_total": f2(paid),
            "progress_percent": round(float(paid / original * 100), 1) if original else 0.0,
            "loans_debt_free_date": max(payoff_dates) if payoff_dates and len(payoff_dates) == len([s for s in summaries if not s["is_paid_off"]]) else None,
        },
    }


@router.get("/plan")
def plan(extra_payment: Decimal = Query(Decimal("0"), ge=0, le=100000),
         user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Compare snowball, avalanche and minimum-only repayment for all loans and cards."""
    return debt_svc.repayment_plan(db, user, extra_payment.quantize(Decimal("0.01")))


@router.post("", status_code=201)
def create_loan(body: LoanCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump()
    bal = data.pop("current_balance")
    loan = Loan(user_id=user.id, opening_balance=bal, current_balance=bal, **data)
    db.add(loan)
    db.commit()
    return debt_svc.loan_summary(db, loan)


@router.get("/{loan_id}")
def get_loan(loan_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return debt_svc.loan_summary(db, get_owned(db, Loan, loan_id, user, "Loan"))


@router.patch("/{loan_id}")
def update_loan(loan_id: int, body: LoanUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    loan = get_owned(db, Loan, loan_id, user, "Loan")
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is None and k not in ("notes", "lender", "expected_payoff_date"):
            continue
        setattr(loan, k, v)
    if loan.original_amount < loan.current_balance:
        raise HTTPException(status_code=422, detail="Original amount can't be lower than the remaining balance.")
    db.commit()
    return debt_svc.loan_summary(db, loan)


@router.delete("/{loan_id}", response_model=Message)
def delete_loan(loan_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Deletes the loan record and its repayment history. Bank transactions for past
    repayments are kept (that money really left your account) but unlinked."""
    loan = get_owned(db, Loan, loan_id, user, "Loan")
    from app.models import Transaction

    for rep in db.scalars(select(LoanRepayment).where(LoanRepayment.loan_id == loan.id)):
        if rep.transaction_id:
            tx = db.get(Transaction, rep.transaction_id)
            if tx:
                tx.source = "manual"
    db.delete(loan)
    db.commit()
    return Message(message="Loan deleted.")


@router.get("/{loan_id}/repayments", response_model=list[RepaymentOut])
def list_repayments(loan_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    loan = get_owned(db, Loan, loan_id, user, "Loan")
    names = dict(db.execute(select(BankAccount.id, BankAccount.name).where(BankAccount.user_id == user.id)).all())
    out = []
    for r in db.scalars(select(LoanRepayment).where(LoanRepayment.loan_id == loan.id).order_by(LoanRepayment.date.desc(), LoanRepayment.id.desc())):
        o = RepaymentOut.model_validate(r)
        o.account_name = names.get(r.account_id)
        out.append(o)
    return out


@router.post("/{loan_id}/repayments", status_code=201)
def add_repayment(loan_id: int, body: RepaymentCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Record a repayment. Interest for the month (balance × APR ÷ 12) is covered
    first and the rest reduces the principal, unless ``principal_only`` is set.
    If an account is chosen, a matching expense (Debt Payments) is recorded there."""
    loan = get_owned(db, Loan, loan_id, user, "Loan")
    debt_svc.record_repayment(db, user, loan, body.amount, body.date, body.account_id, body.notes, body.principal_only)
    db.commit()
    return debt_svc.loan_summary(db, loan)


@router.delete("/repayments/{repayment_id}", response_model=Message)
def delete_repayment(repayment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rep = get_owned(db, LoanRepayment, repayment_id, user, "Repayment")
    debt_svc.delete_repayment(db, rep)
    db.commit()
    return Message(message="Repayment deleted and balances restored.")
