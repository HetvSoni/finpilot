"""Ledger service: the single place where transactions are written and where
account / credit-card balances are maintained.

Balances are *recomputed* from an opening balance plus all related transactions
inside the same database transaction as the change. Recomputation is
idempotent, so creating, editing or deleting a transaction can never apply a
balance adjustment twice.
"""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import BankAccount, CreditCard, CreditPayment, LoanRepayment, Transaction, User
from app.services.categories import get_usable_category
from app.utils.money import ZERO, fmt_money

INFLOW_TYPES = {"income", "transfer_in"}
CASHFLOW_TYPES = {"income", "expense"}
TRANSFER_TYPES = {"transfer_in", "transfer_out"}
LOCKED_SOURCES = {"credit_payment": "Credit", "loan_repayment": "Debt"}


def signed_amount(t: Transaction) -> Decimal:
    return t.amount if t.type in INFLOW_TYPES else -t.amount


# --------------------------------------------------------------------------- balances

def recalc_account(db: Session, account_id: int | None) -> None:
    if account_id is None:
        return
    db.flush()
    acct = db.get(BankAccount, account_id)
    if acct is None:
        return
    rows = db.execute(
        select(Transaction.type, Transaction.is_pending, func.sum(Transaction.amount))
        .where(Transaction.account_id == account_id)
        .group_by(Transaction.type, Transaction.is_pending)
    ).all()
    posted, pending_out = ZERO, ZERO
    for typ, pending, total in rows:
        total = total or ZERO
        signed = total if typ in INFLOW_TYPES else -total
        if pending:
            if signed < 0:
                pending_out += -signed
        else:
            posted += signed
    acct.current_balance = acct.opening_balance + posted
    acct.available_balance = acct.current_balance - pending_out


def recalc_card(db: Session, card_id: int | None) -> None:
    if card_id is None:
        return
    db.flush()
    card = db.get(CreditCard, card_id)
    if card is None:
        return
    rows = db.execute(
        select(Transaction.type, func.sum(Transaction.amount))
        .where(Transaction.credit_card_id == card_id)
        .group_by(Transaction.type)
    ).all()
    owed = card.opening_balance
    for typ, total in rows:
        total = total or ZERO
        owed += -total if typ in INFLOW_TYPES else total
    card.current_balance = owed


def _assert_card_within_limit(db: Session, card_id: int | None) -> None:
    if card_id is None:
        return
    card = db.get(CreditCard, card_id)
    if card and card.current_balance > card.credit_limit:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"This charge would put {card.name} over its {fmt_money(card.credit_limit)} credit limit "
                f"(balance would be {fmt_money(card.current_balance)})."
            ),
        )


# --------------------------------------------------------------------------- validation helpers

def _owned_account(db: Session, user: User, account_id: int) -> BankAccount:
    acct = db.get(BankAccount, account_id)
    if acct is None or acct.user_id != user.id:
        raise HTTPException(status_code=404, detail="Account not found.")
    return acct


def _owned_card(db: Session, user: User, card_id: int) -> CreditCard:
    card = db.get(CreditCard, card_id)
    if card is None or card.user_id != user.id:
        raise HTTPException(status_code=404, detail="Credit card not found.")
    return card


def _validate_cashflow_fields(db: Session, user: User, data: dict) -> dict:
    account_id, card_id = data.get("account_id"), data.get("credit_card_id")
    if bool(account_id) == bool(card_id):
        raise HTTPException(status_code=422, detail="Choose exactly one bank account or credit card.")
    if account_id:
        _owned_account(db, user, account_id)
        if data.get("payment_method") == "credit_card":
            data["payment_method"] = "debit_card"
    if card_id:
        _owned_card(db, user, card_id)
        data["payment_method"] = "credit_card"
    category = get_usable_category(db, data["category_id"], user.id) if data.get("category_id") else None
    if category is None:
        raise HTTPException(status_code=422, detail="Please choose a valid category.")
    if category.type != data["type"]:
        raise HTTPException(
            status_code=422,
            detail=f"Category '{category.name}' is an {category.type} category and cannot be used for {data['type']}.",
        )
    if not data.get("is_recurring"):
        data["recurrence"] = None
    elif not data.get("recurrence"):
        data["recurrence"] = "monthly"
    return data


def ensure_editable(t: Transaction) -> None:
    if t.source in LOCKED_SOURCES:
        module = LOCKED_SOURCES[t.source]
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"This transaction was created by a {t.source.replace('_', ' ')}. Manage it from the {module} page.",
        )


# --------------------------------------------------------------------------- income / expense

def create_transaction(db: Session, user: User, data: dict, source: str = "manual") -> Transaction:
    data = _validate_cashflow_fields(db, user, dict(data))
    t = Transaction(user_id=user.id, source=source, **data)
    db.add(t)
    recalc_account(db, t.account_id)
    recalc_card(db, t.credit_card_id)
    _assert_card_within_limit(db, t.credit_card_id)
    return t


def update_transaction(db: Session, user: User, t: Transaction, changes: dict) -> Transaction:
    ensure_editable(t)
    if t.type in TRANSFER_TYPES:
        return update_transfer(db, user, t, changes)
    merged = {
        "account_id": t.account_id,
        "credit_card_id": t.credit_card_id,
        "category_id": t.category_id,
        "type": t.type,
        "amount": t.amount,
        "description": t.description,
        "date": t.date,
        "notes": t.notes,
        "payment_method": t.payment_method,
        "is_recurring": t.is_recurring,
        "recurrence": t.recurrence,
        "is_pending": t.is_pending,
    }
    merged.update(changes)
    if "account_id" in changes and changes["account_id"]:
        merged["credit_card_id"] = changes.get("credit_card_id")
    if "credit_card_id" in changes and changes["credit_card_id"]:
        merged["account_id"] = changes.get("account_id")
    merged = _validate_cashflow_fields(db, user, merged)
    old_account, old_card = t.account_id, t.credit_card_id
    for key, value in merged.items():
        setattr(t, key, value)
    for acct_id in {old_account, t.account_id}:
        recalc_account(db, acct_id)
    for card_id in {old_card, t.credit_card_id}:
        recalc_card(db, card_id)
    _assert_card_within_limit(db, t.credit_card_id)
    return t


def delete_transaction(db: Session, user: User, t: Transaction) -> None:
    ensure_editable(t)
    if t.transfer_group:
        delete_transfer_group(db, t.transfer_group)
        return
    account_id, card_id = t.account_id, t.credit_card_id
    db.delete(t)
    recalc_account(db, account_id)
    recalc_card(db, card_id)


# --------------------------------------------------------------------------- transfers

def create_transfer(
    db: Session,
    user: User,
    from_account_id: int,
    to_account_id: int,
    amount: Decimal,
    on: date,
    description: str | None = None,
    notes: str | None = None,
    source: str = "transfer",
) -> str:
    if from_account_id == to_account_id:
        raise HTTPException(status_code=422, detail="Choose two different accounts for a transfer.")
    src = _owned_account(db, user, from_account_id)
    dst = _owned_account(db, user, to_account_id)
    group = str(uuid.uuid4())
    desc = description or f"Transfer from {src.name} to {dst.name}"
    common = dict(user_id=user.id, amount=amount, date=on, notes=notes, transfer_group=group,
                  payment_method="bank_transfer", source=source)
    db.add(Transaction(account_id=src.id, type="transfer_out", description=desc, **common))
    db.add(Transaction(account_id=dst.id, type="transfer_in", description=desc, **common))
    recalc_account(db, src.id)
    recalc_account(db, dst.id)
    return group


def update_transfer(db: Session, user: User, t: Transaction, changes: dict) -> Transaction:
    legs = list(db.scalars(select(Transaction).where(Transaction.transfer_group == t.transfer_group)))
    allowed = {k: v for k, v in changes.items() if k in {"amount", "date", "description", "notes"} and v is not None}
    if "notes" in changes:
        allowed["notes"] = changes["notes"]
    for leg in legs:
        for k, v in allowed.items():
            setattr(leg, k, v)
    for leg in legs:
        recalc_account(db, leg.account_id)
        recalc_card(db, leg.credit_card_id)
    return t


def delete_transfer_group(db: Session, group: str) -> None:
    legs = list(db.scalars(select(Transaction).where(Transaction.transfer_group == group)))
    touched_accounts = {leg.account_id for leg in legs}
    touched_cards = {leg.credit_card_id for leg in legs}
    for leg in legs:
        db.delete(leg)
    for a in touched_accounts:
        recalc_account(db, a)
    for c in touched_cards:
        recalc_card(db, c)


# --------------------------------------------------------------------------- credit card payments

def record_card_payment(
    db: Session, user: User, card: CreditCard, amount: Decimal, on: date,
    account_id: int | None, notes: str | None = None,
) -> CreditPayment:
    if amount > card.current_balance:
        raise HTTPException(
            status_code=422,
            detail=f"Payment exceeds the outstanding balance of {fmt_money(card.current_balance)}.",
        )
    group = str(uuid.uuid4())
    desc = f"Payment to {card.name}"
    common = dict(user_id=user.id, amount=amount, date=on, transfer_group=group,
                  payment_method="bank_transfer", source="credit_payment", notes=notes)
    if account_id:
        acct = _owned_account(db, user, account_id)
        db.add(Transaction(account_id=acct.id, type="transfer_out", description=desc, **common))
    db.add(Transaction(credit_card_id=card.id, type="transfer_in", description=desc, **common))
    payment = CreditPayment(
        user_id=user.id, credit_card_id=card.id, account_id=account_id, amount=amount,
        date=on, notes=notes, transfer_group=group,
    )
    db.add(payment)
    recalc_card(db, card.id)
    recalc_account(db, account_id)
    return payment


def delete_card_payment(db: Session, payment: CreditPayment) -> None:
    delete_transfer_group(db, payment.transfer_group)
    db.delete(payment)


# --------------------------------------------------------------------------- account deletion

def delete_account(db: Session, user: User, account: BankAccount) -> None:
    """Delete an account, its transactions, and the matching legs of any transfers
    or card payments so no other balance is left half-linked."""
    groups = set(
        db.scalars(
            select(Transaction.transfer_group).where(
                Transaction.account_id == account.id, Transaction.transfer_group.is_not(None)
            )
        )
    )
    for g in groups:
        payment = db.scalar(select(CreditPayment).where(CreditPayment.transfer_group == g))
        if payment is not None:
            # The card was still paid: keep the card-side leg, drop only this account's leg.
            payment.account_id = None
            continue
        delete_transfer_group(db, g)  # internal transfer: remove both legs
    # Loan repayments paid from this account keep their history but lose the link.
    db.execute(
        LoanRepayment.__table__.update().where(LoanRepayment.account_id == account.id).values(
            account_id=None, transaction_id=None
        )
    )
    db.execute(delete(Transaction).where(Transaction.account_id == account.id))
    db.delete(account)
    db.flush()
