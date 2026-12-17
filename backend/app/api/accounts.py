from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_owned
from app.database.session import get_db
from app.models import BankAccount, Transaction, User
from app.schemas.common import Message
from app.schemas.finance import AccountCreate, AccountOut, AccountUpdate, SimulatedConnectRequest
from app.services import analytics, bank_simulator, ledger
from app.utils.money import f2

router = APIRouter(prefix="/api/accounts", tags=["Bank accounts"])


def _counts(db: Session, user_id: int) -> dict[int, int]:
    return dict(db.execute(
        select(Transaction.account_id, func.count(Transaction.id))
        .where(Transaction.user_id == user_id, Transaction.account_id.is_not(None))
        .group_by(Transaction.account_id)
    ).all())


def _out(acct: BankAccount, count: int = 0) -> AccountOut:
    out = AccountOut.model_validate(acct)
    out.transaction_count = count
    return out


@router.get("", response_model=list[AccountOut])
def list_accounts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    counts = _counts(db, user.id)
    accounts = db.scalars(select(BankAccount).where(BankAccount.user_id == user.id)
                          .order_by(BankAccount.account_type, BankAccount.name))
    return [_out(a, counts.get(a.id, 0)) for a in accounts]


@router.get("/summary")
def accounts_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pos = analytics.balance_totals(db, user.id)
    available = db.scalar(select(func.sum(BankAccount.available_balance)).where(BankAccount.user_id == user.id))
    return {"total_balance": f2(pos["cash"]), "checking": f2(pos["checking"]), "savings": f2(pos["savings"]),
            "available": f2(available or 0), "count": int(pos["account_count"])}


@router.post("", response_model=AccountOut, status_code=201)
def create_account(body: AccountCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    acct = BankAccount(user_id=user.id, **body.model_dump())
    acct.current_balance = acct.opening_balance
    acct.available_balance = acct.opening_balance
    db.add(acct)
    db.commit()
    return _out(acct)


@router.get("/institutions")
def demo_institutions(_: User = Depends(get_current_user)):
    """Fictional demo institutions for the simulated connection flow."""
    return bank_simulator.INSTITUTIONS


@router.post("/connect-simulated", response_model=AccountOut, status_code=201)
def connect_simulated(body: SimulatedConnectRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Simulate linking an account at a fictional institution. No credentials are
    requested or stored; sample transactions are generated and auto-categorized."""
    acct = bank_simulator.connect_account(db, user, body.institution_id, body.account_template_id, body.nickname)
    db.commit()
    return _out(acct, _counts(db, user.id).get(acct.id, 0))


@router.get("/{account_id}", response_model=AccountOut)
def get_account(account_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    acct = get_owned(db, BankAccount, account_id, user, "Account")
    return _out(acct, _counts(db, user.id).get(acct.id, 0))


@router.patch("/{account_id}", response_model=AccountOut)
def update_account(account_id: int, body: AccountUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    acct = get_owned(db, BankAccount, account_id, user, "Account")
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is None and k not in ("notes", "account_number_mask"):
            continue
        setattr(acct, k, v)
    ledger.recalc_account(db, acct.id)  # opening balance may have changed
    db.commit()
    return _out(acct, _counts(db, user.id).get(acct.id, 0))


@router.delete("/{account_id}", response_model=Message)
def delete_account(account_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    acct = get_owned(db, BankAccount, account_id, user, "Account")
    name = acct.name
    ledger.delete_account(db, user, acct)
    db.commit()
    return Message(message=f"{name} and its transactions were deleted.")
