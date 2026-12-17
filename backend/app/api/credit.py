from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_owned
from app.database.session import get_db
from app.models import BankAccount, CreditCard, CreditPayment, Loan, Transaction, User
from app.schemas.common import Message
from app.schemas.finance import CreditCardCreate, CreditCardUpdate, CreditPaymentCreate, CreditPaymentOut
from app.services import analytics, credit as credit_svc, ledger
from app.utils.money import f2, pct

router = APIRouter(prefix="/api/credit", tags=["Credit cards"])


@router.get("/overview")
def overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cards = list(db.scalars(select(CreditCard).where(CreditCard.user_id == user.id).order_by(CreditCard.name)))
    pos = analytics.balance_totals(db, user.id)
    util = pct(pos["card_debt"], pos["card_limit"]) if pos["card_limit"] else 0.0
    rating, note = credit_svc.utilization_rating(util)
    has_loans = db.scalar(select(Loan.id).where(Loan.user_id == user.id).limit(1)) is not None
    return {
        "cards": [credit_svc.card_summary(db, c) for c in cards],
        "totals": {
            "credit_limit": f2(pos["card_limit"]), "balance": f2(pos["card_debt"]),
            "available": f2(pos["card_limit"] - pos["card_debt"]), "utilization": util,
            "utilization_rating": rating, "utilization_note": note,
            "minimum_due": f2(sum((credit_svc.minimum_payment(c.current_balance) for c in cards), 0)),
        },
        "simulated_score": credit_svc.simulated_credit_score(db, user.id, cards, util, bool(cards) and has_loans),
    }


@router.post("/cards", status_code=201)
def create_card(body: CreditCardCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump()
    opening = data.pop("current_balance")
    card = CreditCard(user_id=user.id, opening_balance=opening, current_balance=opening, **data)
    db.add(card)
    db.commit()
    return credit_svc.card_summary(db, card)


@router.get("/cards/{card_id}")
def get_card(card_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    card = get_owned(db, CreditCard, card_id, user, "Credit card")
    return credit_svc.card_summary(db, card)


@router.patch("/cards/{card_id}")
def update_card(card_id: int, body: CreditCardUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    card = get_owned(db, CreditCard, card_id, user, "Credit card")
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is None and k not in ("notes", "last4"):
            continue
        setattr(card, k, v)
    if card.credit_limit < card.current_balance:
        raise HTTPException(status_code=422, detail="The credit limit can't be lower than the current balance.")
    db.commit()
    return credit_svc.card_summary(db, card)


@router.delete("/cards/{card_id}", response_model=Message)
def delete_card(card_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Deletes the card with its purchases and payment records. The bank-account
    side of past payments is kept (that money really left the account) as a
    plain outgoing transfer, so account balances do not change."""
    card = get_owned(db, CreditCard, card_id, user, "Credit card")
    for p in list(db.scalars(select(CreditPayment).where(CreditPayment.credit_card_id == card.id))):
        for leg in db.scalars(select(Transaction).where(Transaction.transfer_group == p.transfer_group,
                                                        Transaction.account_id.is_not(None))):
            leg.source = "transfer"
            leg.description = f"{leg.description} (card removed)"
        db.delete(p)
    db.execute(delete(Transaction).where(Transaction.credit_card_id == card.id))
    db.delete(card)
    db.commit()
    return Message(message="Credit card deleted.")


@router.get("/cards/{card_id}/payments", response_model=list[CreditPaymentOut])
def list_payments(card_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    card = get_owned(db, CreditCard, card_id, user, "Credit card")
    names = dict(db.execute(select(BankAccount.id, BankAccount.name).where(BankAccount.user_id == user.id)).all())
    out = []
    for p in db.scalars(select(CreditPayment).where(CreditPayment.credit_card_id == card.id).order_by(CreditPayment.date.desc())):
        o = CreditPaymentOut.model_validate(p)
        o.account_name = names.get(p.account_id)
        out.append(o)
    return out


@router.post("/cards/{card_id}/payments", status_code=201)
def make_payment(card_id: int, body: CreditPaymentCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Record a payment you made toward this card (FinPilot does not move real
    money). If a bank account is chosen, its balance is reduced by a linked transfer."""
    card = get_owned(db, CreditCard, card_id, user, "Credit card")
    ledger.record_card_payment(db, user, card, body.amount, body.date, body.account_id, body.notes)
    db.commit()
    return credit_svc.card_summary(db, card)


@router.delete("/payments/{payment_id}", response_model=Message)
def delete_payment(payment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, CreditPayment, payment_id, user, "Payment")
    ledger.delete_card_payment(db, p)
    db.commit()
    return Message(message="Payment deleted and balances restored.")


@router.get("/cards/{card_id}/transactions")
def card_transactions(card_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.api.transactions import serialize

    card = get_owned(db, CreditCard, card_id, user, "Credit card")
    rows = list(db.scalars(select(Transaction).where(Transaction.credit_card_id == card.id)
                           .order_by(Transaction.date.desc(), Transaction.id.desc()).limit(50)).unique())
    return serialize(db, user.id, rows)

