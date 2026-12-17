"""Import data from a Plaid Sandbox connection into FinPilot's modules.

One link fills several modules at once:
  depository accounts (checking/savings/CD/money market)  -> Accounts
  credit accounts + Liabilities (limit, APR, due date)     -> Credit
  loan accounts + Liabilities (rate, payment, due date)    -> Debt
  transactions (personal_finance_category)                 -> Transactions (categorised) -> Budgets
Investment/brokerage accounts are deliberately skipped (FinPilot has no investment features).

Balances: FinPilot recomputes balances from opening_balance + transactions. After every sync we set
opening_balance so the recomputed balance equals the balance Plaid reports, so history and balance agree.
"""
from __future__ import annotations

import time
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import BankAccount, CreditCard, Loan, LoanRepayment, PlaidItem, Transaction, User
from app.services import ledger
from app.services.categories import get_category_by_name
from app.services.categorizer import suggest_category
from app.services.plaid_client import PlaidError, call, decrypt_token, encrypt_token

ZERO = Decimal("0")
SANDBOX_NOTE = "Linked via Plaid Sandbox — fake institution and test data, not a real bank."

DEPOSITORY_TYPES = {"checking": "checking", "savings": "savings", "cd": "savings", "money market": "savings",
                    "hsa": "savings", "cash management": "checking", "prepaid": "checking", "paypal": "checking"}
LOAN_TYPES = {"student": "student", "mortgage": "home", "auto": "car", "home equity": "home",
              "line of credit": "personal", "loan": "other", "consumer": "personal"}

# Plaid personal_finance_category (detailed first, then primary) -> FinPilot expense category
DETAILED_MAP = {
    "FOOD_AND_DRINK_GROCERIES": "Groceries",
    "RENT_AND_UTILITIES_RENT": "Housing",
    "GENERAL_SERVICES_EDUCATION": "Education",
    "ENTERTAINMENT_TV_AND_MOVIES": "Entertainment",
    "GENERAL_MERCHANDISE_ONLINE_MARKETPLACES": "Shopping",
}
PRIMARY_MAP = {
    "FOOD_AND_DRINK": "Dining", "GENERAL_MERCHANDISE": "Shopping", "TRANSPORTATION": "Transportation",
    "TRAVEL": "Travel", "RENT_AND_UTILITIES": "Utilities", "ENTERTAINMENT": "Entertainment",
    "MEDICAL": "Healthcare", "PERSONAL_CARE": "Healthcare", "HOME_IMPROVEMENT": "Housing",
    "LOAN_PAYMENTS": "Debt Payments", "BANK_FEES": "Other", "GENERAL_SERVICES": "Other",
    "GOVERNMENT_AND_NON_PROFIT": "Other",
}


def _d(v) -> Decimal | None:
    return None if v is None else Decimal(str(v)).quantize(Decimal("0.01"))


def _day(iso: str | None, default: int) -> int:
    try:
        return date.fromisoformat(iso).day if iso else default
    except ValueError:
        return default


# --------------------------------------------------------------------------- link flow

def create_link_token(user: User) -> str:
    data = call("/link/token/create", {
        "user": {"client_user_id": f"finpilot-{user.id}"},
        "client_name": "FinPilot",
        "products": ["transactions"],
        "optional_products": ["liabilities"],
        "country_codes": ["US"],
        "language": "en",
        "transactions": {"days_requested": 90},
    })
    return data["link_token"]


def exchange_and_import(db: Session, user: User, public_token: str, institution_id: str | None,
                        institution_name: str | None) -> tuple[PlaidItem, dict]:
    if institution_id and db.scalar(select(PlaidItem.id).where(
            PlaidItem.user_id == user.id, PlaidItem.institution_id == institution_id)):
        raise PlaidError("ALREADY_LINKED", f"{institution_name or 'This institution'} is already linked. "
                         "Use “Sync now” to fetch new data.", 409)
    data = call("/item/public_token/exchange", {"public_token": public_token})
    item = PlaidItem(user_id=user.id, item_id=data["item_id"], access_token_enc=encrypt_token(data["access_token"]),
                     institution_id=institution_id, institution_name=institution_name or "Plaid Sandbox bank")
    db.add(item)
    db.flush()
    summary = sync_item(db, item, wait_for_transactions=True)
    return item, summary


# --------------------------------------------------------------------------- sync

def sync_item(db: Session, item: PlaidItem, wait_for_transactions: bool = False) -> dict:
    token = decrypt_token(item.access_token_enc)
    accounts = call("/accounts/get", {"access_token": token})["accounts"]
    liabilities = _liabilities(token)
    created = _upsert_accounts(db, item, accounts, liabilities)
    tx = _sync_transactions(db, item, token, wait_for_transactions)
    _reconcile_balances(db, item, accounts)
    item.last_synced_at = datetime.now(timezone.utc).replace(tzinfo=None)
    return {**created, **tx}


def _liabilities(token: str) -> dict:
    try:
        return call("/liabilities/get", {"access_token": token}).get("liabilities") or {}
    except PlaidError:
        return {}  # institution/product without Liabilities: cards and loans still import from balances


def _upsert_accounts(db: Session, item: PlaidItem, accounts: list[dict], liabilities: dict) -> dict:
    credit_info = {c["account_id"]: c for c in liabilities.get("credit") or []}
    loan_info = {l["account_id"]: l for kind in ("student", "mortgage") for l in liabilities.get(kind) or []}
    counts = {"accounts": 0, "credit_cards": 0, "loans": 0, "skipped": 0}
    today = date.today()

    for a in accounts:
        pid, typ, sub = a["account_id"], a.get("type"), (a.get("subtype") or "").lower()
        name = (a.get("official_name") or a.get("name") or "Account")[:120]
        bal = a.get("balances") or {}
        current = _d(bal.get("current")) or ZERO

        if typ == "depository":
            if db.scalar(select(BankAccount.id).where(BankAccount.user_id == item.user_id,
                                                      BankAccount.plaid_account_id == pid)):
                continue
            db.add(BankAccount(user_id=item.user_id, name=name, account_type=DEPOSITORY_TYPES.get(sub, "checking"),
                               institution=item.institution_name, account_number_mask=a.get("mask"),
                               opening_balance=current, is_simulated_connection=True, notes=SANDBOX_NOTE,
                               plaid_account_id=pid, plaid_item_id=item.id))
            counts["accounts"] += 1

        elif typ == "credit":
            if db.scalar(select(CreditCard.id).where(CreditCard.user_id == item.user_id,
                                                     CreditCard.plaid_account_id == pid)):
                continue
            info = credit_info.get(pid, {})
            aprs = info.get("aprs") or []
            apr = next((x["apr_percentage"] for x in aprs if x.get("apr_type") == "purchase_apr"),
                       aprs[0]["apr_percentage"] if aprs else 0)
            limit = _d(bal.get("limit")) or ((current + (_d(bal.get("available")) or ZERO)) or Decimal("1000"))
            db.add(CreditCard(user_id=item.user_id, name=name, issuer=item.institution_name, last4=a.get("mask"),
                              credit_limit=max(limit, current, Decimal("1")), opening_balance=current,
                              current_balance=current, apr=_d(apr) or ZERO,
                              statement_day=_day(info.get("last_statement_issue_date"), 1),
                              due_day=_day(info.get("next_payment_due_date"), 25), notes=SANDBOX_NOTE,
                              plaid_account_id=pid, plaid_item_id=item.id))
            counts["credit_cards"] += 1

        elif typ == "loan":
            if db.scalar(select(Loan.id).where(Loan.user_id == item.user_id, Loan.plaid_account_id == pid)):
                continue
            info = loan_info.get(pid, {})
            rate = info.get("interest_rate_percentage")
            if rate is None:
                rate = (info.get("interest_rate") or {}).get("percentage", 0)
            payment = (_d(info.get("minimum_payment_amount")) or _d(info.get("next_monthly_payment"))
                       or _d(info.get("last_payment_amount")))
            note = SANDBOX_NOTE
            if not payment:
                payment = max(Decimal("25"), (current * Decimal("0.01")).quantize(Decimal("0.01")))
                note += " Monthly payment estimated at 1% of the balance (not reported by the institution)."
            try:
                start = date.fromisoformat(info["origination_date"]) if info.get("origination_date") else today
            except ValueError:
                start = today
            original = _d(info.get("origination_principal_amount")) or current
            db.add(Loan(user_id=item.user_id, name=(info.get("loan_name") or name)[:120],
                        loan_type=LOAN_TYPES.get(sub, "other"), lender=item.institution_name,
                        original_amount=max(original, current), opening_balance=current, current_balance=current,
                        interest_rate=_d(rate) or ZERO, monthly_payment=payment,
                        due_day=_day(info.get("next_payment_due_date"), 1), start_date=start, notes=note,
                        plaid_account_id=pid, plaid_item_id=item.id))
            counts["loans"] += 1

        else:  # investment, brokerage, other: outside FinPilot's scope
            counts["skipped"] += 1
    db.flush()
    return counts


def _category(db: Session, t: dict, typ: str):
    if typ == "income":
        detailed = ((t.get("personal_finance_category") or {}).get("detailed") or "")
        name = "Salary" if detailed == "INCOME_WAGES" else None
    else:
        pfc = t.get("personal_finance_category") or {}
        name = DETAILED_MAP.get(pfc.get("detailed") or "") or PRIMARY_MAP.get(pfc.get("primary") or "")
    if not name:
        guess = suggest_category(t.get("merchant_name") or t.get("name") or "", typ)
        name = guess[1] if guess else ("Other" if typ == "expense" else "Other Income")
    return get_category_by_name(db, name, typ)


def _map_transaction(db: Session, item: PlaidItem, t: dict) -> dict | None:
    pid = t["account_id"]
    acct = db.scalar(select(BankAccount).where(BankAccount.user_id == item.user_id, BankAccount.plaid_account_id == pid))
    card = None if acct else db.scalar(select(CreditCard).where(CreditCard.user_id == item.user_id,
                                                                 CreditCard.plaid_account_id == pid))
    if not acct and not card:
        return None  # loan / skipped account activity
    amount = _d(t["amount"]) or ZERO  # Plaid: positive = money leaving the account
    pfc = t.get("personal_finance_category") or {}
    primary, detailed = pfc.get("primary") or "", pfc.get("detailed") or ""

    if card:
        typ = "expense" if amount > 0 else "transfer_in"  # purchases vs payments/credits to the card
    elif amount > 0:
        if primary == "TRANSFER_OUT" or detailed == "LOAN_PAYMENTS_CREDIT_CARD_PAYMENT":
            typ = "transfer_out"  # moving own money / paying a card: not spending
        else:
            typ = "expense"
    else:
        typ = "transfer_in" if primary == "TRANSFER_IN" else "income"

    category = _category(db, t, typ) if typ in ("income", "expense") else None
    return {
        "user_id": item.user_id, "account_id": acct.id if acct else None,
        "credit_card_id": card.id if card else None, "category_id": category.id if category else None,
        "type": typ, "amount": abs(amount), "description": (t.get("merchant_name") or t.get("name") or "Transaction")[:200],
        "date": date.fromisoformat(t.get("date")), "is_pending": bool(t.get("pending")),
        "payment_method": "credit_card" if card else ("bank_transfer" if typ != "expense" else "debit_card"),
        "source": "plaid", "notes": "Imported from Plaid Sandbox (test data)",
        "plaid_transaction_id": t["transaction_id"],
    }


def _sync_transactions(db: Session, item: PlaidItem, token: str, wait: bool) -> dict:
    added = modified = removed = 0
    cursor = item.cursor
    deadline = time.monotonic() + (20 if wait else 0)
    while True:
        body = {"access_token": token, "count": 500}
        if cursor:
            body["cursor"] = cursor
        page = call("/transactions/sync", body)
        for t in page.get("added", []):
            if db.scalar(select(Transaction.id).where(Transaction.user_id == item.user_id,
                                                      Transaction.plaid_transaction_id == t["transaction_id"])):
                continue
            row = _map_transaction(db, item, t)
            if row:
                db.add(Transaction(**row))
                added += 1
        for t in page.get("modified", []):
            existing = db.scalar(select(Transaction).where(Transaction.user_id == item.user_id,
                                                           Transaction.plaid_transaction_id == t["transaction_id"]))
            row = _map_transaction(db, item, t)
            if existing and row:
                for k in ("amount", "description", "date", "is_pending", "type"):
                    setattr(existing, k, row[k])
                modified += 1
        for t in page.get("removed", []):
            existing = db.scalar(select(Transaction).where(Transaction.user_id == item.user_id,
                                                           Transaction.plaid_transaction_id == t["transaction_id"]))
            if existing:
                db.delete(existing)
                removed += 1
        cursor = page.get("next_cursor") or cursor
        if page.get("has_more"):
            continue
        # Right after linking, Sandbox may still be generating history: wait briefly for the first batch.
        if (added == 0 and page.get("transactions_update_status") == "NOT_READY"
                and time.monotonic() < deadline):
            time.sleep(2)
            continue
        break
    item.cursor = cursor
    db.flush()
    return {"transactions_added": added, "transactions_modified": modified, "transactions_removed": removed}


def _reconcile_balances(db: Session, item: PlaidItem, accounts: list[dict]) -> None:
    """Make FinPilot's computed balances equal the balances Plaid reports."""
    for a in accounts:
        current = _d((a.get("balances") or {}).get("current"))
        if current is None:
            continue
        pid = a["account_id"]
        acct = db.scalar(select(BankAccount).where(BankAccount.user_id == item.user_id, BankAccount.plaid_account_id == pid))
        if acct:
            acct.opening_balance = ZERO
            ledger.recalc_account(db, acct.id)
            acct.opening_balance = current - acct.current_balance
            ledger.recalc_account(db, acct.id)
            continue
        card = db.scalar(select(CreditCard).where(CreditCard.user_id == item.user_id, CreditCard.plaid_account_id == pid))
        if card:
            card.opening_balance = ZERO
            ledger.recalc_card(db, card.id)
            card.opening_balance = current - card.current_balance
            ledger.recalc_card(db, card.id)
            continue
        loan = db.scalar(select(Loan).where(Loan.user_id == item.user_id, Loan.plaid_account_id == pid))
        if loan:  # keep repayments recorded in FinPilot consistent with the reported balance
            principal = db.scalar(select(func.sum(LoanRepayment.principal_amount))
                                  .where(LoanRepayment.loan_id == loan.id)) or ZERO
            loan.opening_balance = current + principal
            loan.current_balance = current


# --------------------------------------------------------------------------- unlink

def unlink_item(db: Session, item: PlaidItem) -> None:
    """Remove the Plaid connection. Imported accounts and history stay (as unlinked records)."""
    try:
        call("/item/remove", {"access_token": decrypt_token(item.access_token_enc)})
    except PlaidError:
        pass  # already removed on Plaid's side or token unreadable: still remove it locally
    for model in (BankAccount, CreditCard, Loan):
        for rec in db.scalars(select(model).where(model.plaid_item_id == item.id)):
            rec.plaid_item_id = None
            rec.notes = "Previously linked via Plaid Sandbox (connection removed)."
    db.delete(item)
