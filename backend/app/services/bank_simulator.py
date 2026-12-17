"""Simulated bank connection. These institutions are FICTIONAL demo institutions;
no real bank, aggregator (e.g. Plaid) or credential is ever involved."""
from __future__ import annotations

import random
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import BankAccount, Transaction, User
from app.services import ledger
from app.services.categories import get_category_by_name
from app.services.categorizer import suggest_category

INSTITUTIONS = [
    {"id": "demo-national", "name": "Demo National Bank", "color": "#1e3a8a",
     "accounts": [
         {"id": "dnb-checking", "name": "Everyday Checking", "type": "checking", "balance": "2450.00"},
         {"id": "dnb-savings", "name": "Rainy Day Savings", "type": "savings", "balance": "5200.00"},
     ]},
    {"id": "demo-chase", "name": "Demo Chase Bank", "color": "#0f766e",
     "accounts": [
         {"id": "dcb-checking", "name": "Total Checking (Demo)", "type": "checking", "balance": "1875.40"},
         {"id": "dcb-savings", "name": "Premier Savings (Demo)", "type": "savings", "balance": "3900.00"},
     ]},
    {"id": "demo-wells", "name": "Demo Wells Bank", "color": "#9a3412",
     "accounts": [
         {"id": "dwb-checking", "name": "Clear Access Checking", "type": "checking", "balance": "980.25"},
         {"id": "dwb-savings", "name": "Way2Save Savings (Demo)", "type": "savings", "balance": "1500.00"},
     ]},
    {"id": "demo-fcu", "name": "Demo Federal Credit Union", "color": "#6d28d9",
     "accounts": [
         {"id": "dfcu-checking", "name": "Member Checking", "type": "checking", "balance": "3120.00"},
         {"id": "dfcu-savings", "name": "Share Savings", "type": "savings", "balance": "2750.00"},
     ]},
]

CHECKING_MERCHANTS = [
    ("Payroll Deposit — Brightside Co.", 1850, 1850, "income"),
    ("FreshMart Groceries", 45, 120, "expense"),
    ("Green Valley Market", 20, 70, "expense"),
    ("QuickFuel Gas Station", 30, 55, "expense"),
    ("City Power & Light", 70, 95, "expense"),
    ("FiberNet Internet", 60, 60, "expense"),
    ("Corner Bistro Restaurant", 18, 65, "expense"),
    ("Daily Grind Coffee", 4, 9, "expense"),
    ("Metro Transit Pass", 45, 45, "expense"),
    ("Wellness Pharmacy", 10, 40, "expense"),
    ("Northwind Apparel Store", 25, 90, "expense"),
    ("CinemaMax Movie Tickets", 14, 32, "expense"),
]


def get_institution(inst_id: str) -> dict | None:
    return next((i for i in INSTITUTIONS if i["id"] == inst_id), None)


def connect_account(db: Session, user: User, inst_id: str, template_id: str, nickname: str | None = None) -> BankAccount:
    inst = get_institution(inst_id)
    template = next((a for a in inst["accounts"] if a["id"] == template_id), None) if inst else None
    if inst is None or template is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Demo institution or sample account not found.")

    rng = random.Random()
    target_balance = Decimal(template["balance"])
    acct = BankAccount(
        user_id=user.id, name=nickname or template["name"], account_type=template["type"],
        institution=inst["name"], account_number_mask=f"{rng.randint(0, 9999):04d}",
        opening_balance=Decimal("0"), is_simulated_connection=True,
        notes="Simulated connection to a fictional demo institution. No real bank data.",
    )
    db.add(acct)
    db.flush()

    today = date.today()
    txs: list[Transaction] = []

    def add(desc, amount, typ, d):
        guess = suggest_category(desc, typ)
        cat = get_category_by_name(db, guess[1], typ) if guess else get_category_by_name(
            db, "Other" if typ == "expense" else "Other Income", typ)
        txs.append(Transaction(
            user_id=user.id, account_id=acct.id, category_id=cat.id if cat else None, type=typ,
            amount=Decimal(str(amount)).quantize(Decimal("0.01")), description=desc, date=d,
            payment_method="bank_transfer" if typ == "income" else "debit_card", source="simulated_import",
            notes="Imported from simulated demo connection",
        ))

    if template["type"] == "checking":
        for days_ago in range(60, -1, -1):
            d = today - timedelta(days=days_ago)
            if d.day in (1, 15):
                add(CHECKING_MERCHANTS[0][0], CHECKING_MERCHANTS[0][1], "income", d)
            if rng.random() < 0.45:
                desc, lo, hi, typ = rng.choice(CHECKING_MERCHANTS[1:])
                add(desc, round(rng.uniform(lo, hi), 2), typ, d)
    else:
        from app.utils.money import add_months

        for months_ago in (2, 1, 0):
            d = add_months(date(today.year, today.month, 1), -months_ago)
            add("Monthly Interest Payment", round(float(target_balance) * 0.035 / 12, 2), "income", d)

    for t in txs:
        db.add(t)
    db.flush()
    signed_total = sum((ledger.signed_amount(t) for t in txs), Decimal("0"))
    acct.opening_balance = target_balance - signed_total
    ledger.recalc_account(db, acct.id)
    return acct
