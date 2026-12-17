from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, asc, desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_owned
from app.database.session import get_db
from app.models import BankAccount, CreditCard, Transaction, TransactionCategory, User
from app.schemas.common import Message
from app.schemas.finance import (
    CategoryCreate, CategoryOut, TransactionCreate, TransactionOut, TransactionUpdate, TransferCreate,
)
from app.services import ledger
from app.services.categories import get_category_by_name, visible_categories
from app.services.categorizer import suggest_category
from app.utils.money import f2

router = APIRouter(prefix="/api/transactions", tags=["Transactions"])


def serialize(db: Session, user_id: int, rows: list[Transaction]) -> list[TransactionOut]:
    accounts = dict(db.execute(select(BankAccount.id, BankAccount.name).where(BankAccount.user_id == user_id)).all())
    cards = dict(db.execute(select(CreditCard.id, CreditCard.name).where(CreditCard.user_id == user_id)).all())
    out = []
    for t in rows:
        o = TransactionOut.model_validate(t)
        o.category_name = t.category.name if t.category else ("Transfer" if t.type in ledger.TRANSFER_TYPES else None)
        o.category_color = t.category.color if t.category else None
        o.category_icon = t.category.icon if t.category else None
        o.account_name = accounts.get(t.account_id)
        o.credit_card_name = cards.get(t.credit_card_id)
        o.is_locked = t.source in ledger.LOCKED_SOURCES
        out.append(o)
    return out


@router.get("")
def list_transactions(
    q: str | None = Query(None, max_length=100, description="Search description or notes"),
    type: Literal["income", "expense", "transfer"] | None = None,
    category_id: int | None = None,
    account_id: int | None = None,
    credit_card_id: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    min_amount: Decimal | None = Query(None, ge=0),
    max_amount: Decimal | None = Query(None, ge=0),
    sort: Literal["date", "amount", "description", "category"] = "date",
    order: Literal["asc", "desc"] = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conds = [Transaction.user_id == user.id]
    if q:
        like = f"%{q.strip()}%"
        conds.append(or_(Transaction.description.ilike(like), Transaction.notes.ilike(like)))
    if type == "transfer":
        conds.append(Transaction.type.in_(("transfer_in", "transfer_out")))
    elif type:
        conds.append(Transaction.type == type)
    if category_id:
        conds.append(Transaction.category_id == category_id)
    if account_id:
        conds.append(Transaction.account_id == account_id)
    if credit_card_id:
        conds.append(Transaction.credit_card_id == credit_card_id)
    if start_date:
        conds.append(Transaction.date >= start_date)
    if end_date:
        conds.append(Transaction.date <= end_date)
    if min_amount is not None:
        conds.append(Transaction.amount >= min_amount)
    if max_amount is not None:
        conds.append(Transaction.amount <= max_amount)
    where = and_(*conds)

    total = db.scalar(select(func.count(Transaction.id)).where(where)) or 0
    sums = dict(db.execute(select(Transaction.type, func.sum(Transaction.amount)).where(where).group_by(Transaction.type)).all())

    direction = asc if order == "asc" else desc
    stmt = select(Transaction).where(where)
    if sort == "category":
        stmt = stmt.outerjoin(TransactionCategory, Transaction.category_id == TransactionCategory.id).order_by(
            direction(TransactionCategory.name), desc(Transaction.date))
    else:
        col = {"date": Transaction.date, "amount": Transaction.amount, "description": Transaction.description}[sort]
        stmt = stmt.order_by(direction(col), direction(Transaction.id))
    rows = list(db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).unique())

    return {
        "items": serialize(db, user.id, rows),
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": max(1, -(-total // page_size)),
        "totals": {"income": f2(sums.get("income") or 0), "expenses": f2(sums.get("expense") or 0),
                   "net": f2((sums.get("income") or 0) - (sums.get("expense") or 0))},
    }


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return visible_categories(db, user.id)


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(body: CategoryCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    exists = db.scalar(select(TransactionCategory.id).where(
        or_(TransactionCategory.user_id.is_(None), TransactionCategory.user_id == user.id),
        func.lower(TransactionCategory.name) == body.name.lower(), TransactionCategory.type == body.type))
    if exists:
        raise HTTPException(status_code=409, detail="A category with this name already exists.")
    cat = TransactionCategory(user_id=user.id, name=body.name, type=body.type, color=body.color,
                              is_discretionary=body.is_discretionary, icon="tag", is_system=False)
    db.add(cat)
    db.commit()
    return cat


@router.get("/suggest-category")
def suggest(description: str = Query(..., min_length=2, max_length=200), type: Literal["income", "expense"] | None = None,
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Keyword-based category suggestion used while typing a description."""
    guess = suggest_category(description, type)
    if not guess:
        return {"category_id": None, "category_name": None, "type": None}
    cat = get_category_by_name(db, guess[1], guess[0])
    return {"category_id": cat.id if cat else None, "category_name": guess[1], "type": guess[0]}


@router.post("", response_model=TransactionOut, status_code=201)
def create_transaction(body: TransactionCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = ledger.create_transaction(db, user, body.model_dump())
    db.commit()
    return serialize(db, user.id, [t])[0]


@router.post("/transfer", response_model=list[TransactionOut], status_code=201)
def create_transfer(body: TransferCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Move money between two of your accounts. Creates two linked transactions
    that are excluded from income and expense totals."""
    group = ledger.create_transfer(db, user, body.from_account_id, body.to_account_id, body.amount, body.date,
                                   body.description, body.notes)
    db.commit()
    legs = list(db.scalars(select(Transaction).where(Transaction.transfer_group == group).order_by(Transaction.id)))
    return serialize(db, user.id, legs)


@router.get("/{transaction_id}", response_model=TransactionOut)
def get_transaction(transaction_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = get_owned(db, Transaction, transaction_id, user, "Transaction")
    return serialize(db, user.id, [t])[0]


@router.patch("/{transaction_id}", response_model=TransactionOut)
def update_transaction(transaction_id: int, body: TransactionUpdate, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    t = get_owned(db, Transaction, transaction_id, user, "Transaction")
    ledger.update_transaction(db, user, t, body.model_dump(exclude_unset=True))
    db.commit()
    db.refresh(t)
    return serialize(db, user.id, [t])[0]


@router.delete("/{transaction_id}", response_model=Message)
def delete_transaction(transaction_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = get_owned(db, Transaction, transaction_id, user, "Transaction")
    was_transfer = t.transfer_group is not None
    ledger.delete_transaction(db, user, t)
    db.commit()
    return Message(message="Transfer deleted (both sides)." if was_transfer else "Transaction deleted.")
