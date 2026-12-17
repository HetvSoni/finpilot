"""Plaid Sandbox endpoints. The browser only ever sees short-lived link/public tokens;
the access token stays on the server, encrypted."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_owned
from app.database.session import get_db
from app.models import BankAccount, CreditCard, Loan, PlaidItem, Transaction, User
from app.services import plaid_client, plaid_sync
from app.services.plaid_client import PlaidError

router = APIRouter(prefix="/api/plaid", tags=["Plaid Sandbox"])


class ExchangeRequest(BaseModel):
    public_token: str = Field(min_length=10, max_length=200)
    institution_id: str | None = Field(default=None, max_length=40)
    institution_name: str | None = Field(default=None, max_length=120)


class PlaidItemOut(BaseModel):
    id: int
    institution_name: str
    last_synced_at: datetime | None
    created_at: datetime
    accounts: int
    credit_cards: int
    loans: int
    transactions: int


def _fail(e: PlaidError) -> HTTPException:
    return HTTPException(status_code=e.status, detail=e.message)


def _item_out(db: Session, item: PlaidItem) -> PlaidItemOut:
    def count(model):
        return db.scalar(select(func.count()).select_from(model).where(model.plaid_item_id == item.id)) or 0

    acct_ids = select(BankAccount.id).where(BankAccount.plaid_item_id == item.id)
    card_ids = select(CreditCard.id).where(CreditCard.plaid_item_id == item.id)
    txs = db.scalar(select(func.count()).select_from(Transaction).where(
        Transaction.source == "plaid",
        (Transaction.account_id.in_(acct_ids)) | (Transaction.credit_card_id.in_(card_ids)))) or 0
    return PlaidItemOut(id=item.id, institution_name=item.institution_name, last_synced_at=item.last_synced_at,
                        created_at=item.created_at, accounts=count(BankAccount), credit_cards=count(CreditCard),
                        loans=count(Loan), transactions=txs)


@router.get("/status", summary="Is the Plaid Sandbox integration configured?")
def status(_: User = Depends(get_current_user)):
    on = plaid_client.enabled()
    return {"enabled": on, "environment": "sandbox",
            "test_credentials": plaid_client.TEST_CREDENTIALS if on else None}


@router.post("/link-token", summary="Create a short-lived token to open Plaid Link")
def link_token(user: User = Depends(get_current_user)):
    try:
        return {"link_token": plaid_sync.create_link_token(user)}
    except PlaidError as e:
        raise _fail(e) from None


@router.post("/exchange", summary="Finish linking: import accounts, cards, loans and transactions")
def exchange(body: ExchangeRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        item, summary = plaid_sync.exchange_and_import(db, user, body.public_token, body.institution_id,
                                                       body.institution_name)
    except PlaidError as e:
        db.rollback()
        raise _fail(e) from None
    db.commit()
    return {"item": _item_out(db, item), "imported": summary}


@router.get("/items", response_model=list[PlaidItemOut])
def items(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(PlaidItem).where(PlaidItem.user_id == user.id).order_by(PlaidItem.id))
    return [_item_out(db, i) for i in rows]


@router.post("/items/{item_id}/sync", summary="Fetch new transactions and balances")
def sync(item_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = get_owned(db, PlaidItem, item_id, user, "Plaid connection")
    try:
        summary = plaid_sync.sync_item(db, item)
    except PlaidError as e:
        db.rollback()
        raise _fail(e) from None
    db.commit()
    return {"item": _item_out(db, item), "imported": summary}


@router.delete("/items/{item_id}", summary="Unlink (imported records are kept)")
def unlink(item_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = get_owned(db, PlaidItem, item_id, user, "Plaid connection")
    plaid_sync.unlink_item(db, item)
    db.commit()
    return {"message": "Plaid connection removed. Imported accounts and history were kept."}
