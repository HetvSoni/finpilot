"""Demo account seed — ALL DATA IS FICTIONAL.

Generates six months of internally consistent history ending today:
  * Monthly salary $5,000 into checking; typical monthly expenses of about $3,000
    (rent $1,500, groceries ~$400, transportation ~$250, shopping ~$200,
    entertainment ~$150, utilities ~$200, subscriptions ~$50, and the $250
    "other" bucket split into dining ~$150 + miscellaneous ~$100), plus a few
    realistic one-off costs and occasional freelance income.
  * Final balances: checking $4,500.00, high-yield savings $3,000.00 and a goals
    savings account $8,500.00 — exactly, because each opening balance is derived
    from the generated transactions.
  * Credit card: $5,000 limit, $1,000.00 balance (20% utilization).
  * Loans: student loan $15,000.00 and car loan $8,000.00 remaining after the
    recorded repayments (principal/interest split at APR ÷ 12).
  * Goals: emergency fund $2,000 / $10,000, vacation $1,500 / $3,000,
    car savings $8,000 / $15,000. Their total ($11,500) equals the two savings
    accounts, and the monthly goal contributions ($850) equal the monthly
    transfers into savings.

Run directly to (re)create it:  python -m seed.demo_data --reset
"""
from __future__ import annotations

import random
import uuid
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models import (
    AIConversation, AIMessage, BankAccount, Budget, BudgetCategory, CreditCard, CreditPayment, FinancialGoal,
    FinancialInsight, GoalContribution, Loan, LoanRepayment, PaymentReminder, PlaidItem, Transaction, TransactionCategory,
    User, UserProfile,
)
from app.services import debt as debt_svc, goals as goals_svc, ledger
from app.services.plaid_sync import unlink_item
from app.services.categories import ensure_default_categories, get_category_by_name
from app.utils.money import add_months, day_in_month

D = Decimal


def r2(x) -> Decimal:
    return D(str(x)).quantize(D("0.01"), rounding=ROUND_HALF_UP)


def ensure_demo_user(db: Session) -> bool:
    settings = get_settings()
    if db.scalar(select(User.id).where(User.email == settings.demo_email)):
        return False
    seed_demo_user(db)
    return True


DEFAULT_ADMIN_PASSWORD = "FinPilot@Admin1"


def ensure_admin_user(db: Session) -> bool:
    """Create the local administrator account (no financial data of its own)."""
    settings = get_settings()
    existing = db.scalar(select(User).where(User.email == settings.admin_email))
    if existing:
        existing.is_admin = True
        return False
    if settings.environment != "local-demo" and settings.admin_password == DEFAULT_ADMIN_PASSWORD:
        # On a public deployment the documented default password must never work: require ADMIN_PASSWORD.
        return False
    user = User(email=settings.admin_email, full_name="FinPilot Admin", is_admin=True,
                password_hash=hash_password(settings.admin_password))
    user.profile = UserProfile(occupation="Local administrator")
    db.add(user)
    return True


def seed_demo_user(db: Session) -> User:
    settings = get_settings()
    ensure_default_categories(db)
    user = User(email=settings.demo_email, full_name="Alex Morgan", is_demo=True,
                password_hash=hash_password(settings.demo_password))
    user.profile = UserProfile(occupation="Marketing Coordinator (demo persona)")
    db.add(user)
    db.flush()
    _populate(db, user)
    return user


def reset_demo_data(db: Session, user: User) -> None:
    uid = user.id
    for item in db.scalars(select(PlaidItem).where(PlaidItem.user_id == uid)):
        unlink_item(db, item)
    db.flush()
    db.execute(delete(AIMessage).where(AIMessage.user_id == uid))
    db.execute(delete(AIConversation).where(AIConversation.user_id == uid))
    db.execute(delete(FinancialInsight).where(FinancialInsight.user_id == uid))
    db.execute(delete(PaymentReminder).where(PaymentReminder.user_id == uid))
    db.execute(delete(GoalContribution).where(GoalContribution.user_id == uid))
    db.execute(delete(FinancialGoal).where(FinancialGoal.user_id == uid))
    db.execute(delete(LoanRepayment).where(LoanRepayment.user_id == uid))
    db.execute(delete(Loan).where(Loan.user_id == uid))
    db.execute(delete(CreditPayment).where(CreditPayment.user_id == uid))
    db.execute(delete(Transaction).where(Transaction.user_id == uid))
    db.execute(delete(CreditCard).where(CreditCard.user_id == uid))
    budget_ids = list(db.scalars(select(Budget.id).where(Budget.user_id == uid)))
    if budget_ids:
        db.execute(delete(BudgetCategory).where(BudgetCategory.budget_id.in_(budget_ids)))
    db.execute(delete(Budget).where(Budget.user_id == uid))
    db.execute(delete(BankAccount).where(BankAccount.user_id == uid))
    db.execute(delete(TransactionCategory).where(TransactionCategory.user_id == uid))
    db.expire_all()
    _populate(db, user)


def _populate(db: Session, user: User) -> None:
    rng = random.Random(20261)
    today = date.today()
    cur_month = date(today.year, today.month, 1)
    months = [add_months(cur_month, -i) for i in range(5, -1, -1)]  # oldest -> current
    cat = {c.name: c for c in db.scalars(select(TransactionCategory).where(TransactionCategory.user_id.is_(None)))}

    # ------------------------------------------------------------------ accounts, card
    checking = BankAccount(user_id=user.id, name="Everyday Checking", account_type="checking",
                           institution="Demo National Bank", account_number_mask="4821", opening_balance=D(0),
                           notes="Demo account — fictional data.")
    hysave = BankAccount(user_id=user.id, name="High-Yield Savings", account_type="savings",
                         institution="Demo National Bank", account_number_mask="7730", opening_balance=D(0),
                         notes="Holds the emergency fund. Demo data.")
    goalsave = BankAccount(user_id=user.id, name="Goals Savings", account_type="savings",
                           institution="Demo Federal Credit Union", account_number_mask="1194", opening_balance=D(0),
                           notes="Earmarked for the car and vacation goals. Demo data.")
    card = CreditCard(user_id=user.id, name="Demo Rewards Card", issuer="Demo National Bank", last4="9035",
                      credit_limit=D("5000"), opening_balance=D(0), apr=D("22.99"), statement_day=28, due_day=25,
                      reminder_enabled=True, notes="Demo credit card — fictional data.")
    db.add_all([checking, hysave, goalsave, card])
    db.flush()

    txs: list[Transaction] = []

    def tx(where, category: str | None, typ: str, amount, desc: str, d: date, method: str = "debit_card",
           recurring: bool = False, pending: bool = False, group: str | None = None, source: str = "seed"):
        if d > today:
            return None
        t = Transaction(
            user_id=user.id,
            account_id=where.id if isinstance(where, BankAccount) else None,
            credit_card_id=where.id if isinstance(where, CreditCard) else None,
            category_id=cat[category].id if category else None, type=typ, amount=r2(amount), description=desc,
            date=d, payment_method="credit_card" if isinstance(where, CreditCard) else method,
            is_recurring=recurring, recurrence="monthly" if recurring else None, is_pending=pending,
            transfer_group=group, source=source,
        )
        txs.append(t)
        return t

    def transfer(src, dst, amount, desc, d):
        if d > today:
            return
        g = str(uuid.uuid4())
        tx(src, None, "transfer_out", amount, desc, d, "bank_transfer", group=g, source="transfer")
        tx(dst, None, "transfer_in", amount, desc, d, "bank_transfer", group=g, source="transfer")

    def vary(base, spread=0.12):
        return r2(base * (1 + rng.uniform(-spread, spread)))

    card_payments: list[tuple[date, Decimal]] = []
    for idx, m in enumerate(months):
        y, mo = m.year, m.month
        d = lambda day: day_in_month(y, mo, day)  # noqa: E731
        is_current = (y, mo) == (today.year, today.month)
        offset = len(months) - 1 - idx  # 0 = current month

        # income
        tx(checking, "Salary", "income", 5000, "Brightside Co. — Monthly Salary", d(1), "bank_transfer", recurring=True)
        if offset in (2, 4):
            tx(checking, "Freelance", "income", 650, "Freelance design project", d(17), "bank_transfer")
        tx(hysave, "Other Income", "income", vary(7.5, 0.05), "Savings interest payment", d(28), "bank_transfer")

        # fixed costs
        tx(checking, "Housing", "expense", 1500, "Maple Street Apartments — Rent", d(1), "bank_transfer", recurring=True)
        transfer(checking, hysave, D(300), "Emergency fund contribution", d(2))
        transfer(checking, goalsave, D(550), "Car & vacation savings", d(2))

        # groceries ~$400
        for day, store in ((4, "FreshMart Groceries"), (11, "Green Valley Market"), (18, "FreshMart Groceries"), (25, "Green Valley Market")):
            tx(checking, "Groceries", "expense", vary(100, 0.18), store, d(day))

        # transportation ~$250
        tx(checking, "Transportation", "expense", 90, "Metro Transit Monthly Pass", d(3), recurring=True)
        tx(checking, "Transportation", "expense", vary(55), "QuickFuel Gas Station", d(9))
        tx(checking, "Transportation", "expense", vary(50, 0.3), "CityRide Rideshare", d(16))
        tx(checking, "Transportation", "expense", vary(55), "QuickFuel Gas Station", d(23))

        # utilities ~$200
        tx(checking, "Utilities", "expense", 35, "Metro Water Utility", d(12), "bank_transfer", recurring=True)
        tx(checking, "Utilities", "expense", vary(85, 0.1), "City Power & Light", d(18), "bank_transfer", recurring=True)
        tx(checking, "Utilities", "expense", 60, "FiberNet Internet", d(22), "bank_transfer", recurring=True)
        tx(checking, "Utilities", "expense", 20, "TalkWave Mobile Phone Bill", d(26), "bank_transfer", recurring=True)

        # miscellaneous ("Other") ~$100
        tx(checking, "Other", "expense", 35, "Style Studio Haircut", d(13), "cash")
        tx(checking, "Other", "expense", vary(25, 0.3), "Post Office & Supplies", d(20))
        tx(checking, "Other", "expense", vary(40, 0.3), "Birthday gift", d(27))

        # card spending: subscriptions ~$50, shopping ~$200, entertainment ~$150, dining ~$150
        for day, name, amount in ((5, "StreamFlix Subscription", 15.49), (8, "Tunify Music", 10.99),
                                  (10, "CloudBox Storage", 2.99), (14, "FitLife Gym Membership", 20.00)):
            tx(card, "Subscriptions", "expense", amount, name, d(day), recurring=True)
        if is_current:
            tx(card, "Shopping", "expense", 110, "Northwind Apparel Store", d(5))
            tx(card, "Shopping", "expense", 75.40, "HomeGoods Outlet", d(11))
            tx(card, "Dining", "expense", 48.20, "Corner Bistro Restaurant", d(3))
            tx(card, "Dining", "expense", 52.35, "Sakura Sushi Bar", d(7))
            tx(card, "Dining", "expense", 39.80, "Luigi's Pizza", d(10))
            tx(card, "Entertainment", "expense", 44.50, "CinemaMax Movie Tickets", d(8))
        else:
            tx(card, "Shopping", "expense", vary(85, 0.25), "Northwind Apparel Store", d(6))
            tx(card, "Shopping", "expense", vary(115, 0.25), "HomeGoods Outlet", d(19))
            tx(card, "Entertainment", "expense", vary(40, 0.2), "CinemaMax Movie Tickets", d(8))
            tx(card, "Entertainment", "expense", vary(110, 0.2), "Riverside Concert Hall", d(22))
            for day, place in ((7, "Corner Bistro Restaurant"), (14, "Sakura Sushi Bar"), (21, "Luigi's Pizza"), (28, "Daily Grind Coffee")):
                tx(card, "Dining", "expense", vary(37.5, 0.3), place, d(day))

        # one-off, realistic irregular costs
        if offset == 4:
            tx(card, "Travel", "expense", 420, "Coastline Airlines — weekend trip", d(10))
            tx(checking, "Travel", "expense", 380, "Harbor View Hotel", d(12))
        if offset == 2:
            tx(checking, "Transportation", "expense", 640, "AutoCare Center — brake repair", d(7))
        if offset == 1:
            tx(checking, "Shopping", "expense", 899, "TechHub Electronics — laptop", d(9))
            tx(checking, "Healthcare", "expense", 180, "BrightSmile Dental", d(16))
        if offset == 3:
            tx(checking, "Healthcare", "expense", 45, "Wellness Pharmacy", d(11))
            tx(checking, "Education", "expense", 129, "SkillUp Online Course", d(15))

        # card payment on the due day
        if d(25) <= today:
            card_payments.append((d(25), D("600.00")))

    # pending transaction (shows current vs. available balance)
    tx(checking, "Transportation", "expense", 48.20, "QuickFuel Gas Station (pending)", today, pending=True)

    db.add_all(txs)
    db.flush()

    # ------------------------------------------------------------------ card payments (linked transfers)
    for pay_date, amount in card_payments:
        g = str(uuid.uuid4())
        desc = f"Payment to {card.name}"
        db.add(Transaction(user_id=user.id, account_id=checking.id, type="transfer_out", amount=amount,
                           description=desc, date=pay_date, payment_method="bank_transfer", transfer_group=g,
                           source="credit_payment"))
        db.add(Transaction(user_id=user.id, credit_card_id=card.id, type="transfer_in", amount=amount,
                           description=desc, date=pay_date, payment_method="bank_transfer", transfer_group=g,
                           source="credit_payment"))
        db.add(CreditPayment(user_id=user.id, credit_card_id=card.id, account_id=checking.id, amount=amount,
                             date=pay_date, transfer_group=g))
    db.flush()

    # ------------------------------------------------------------------ loans with repayment history
    debt_cat = get_category_by_name(db, "Debt Payments")
    loan_specs = [
        dict(name="Student Loan", loan_type="student", lender="Demo Education Finance", original=D("25000"),
             target=D("15000"), rate=D("5.50"), payment=D("200"), due_day=15, start=date(2021, 9, 1)),
        dict(name="Car Loan", loan_type="car", lender="Demo Auto Credit", original=D("20000"),
             target=D("8000"), rate=D("6.90"), payment=D("350"), due_day=20, start=date(2023, 4, 20)),
    ]
    for spec in loan_specs:
        pay_dates = [day_in_month(m.year, m.month, spec["due_day"]) for m in months]
        pay_dates = [p for p in pay_dates if p <= today]
        r = spec["rate"] / 100 / 12
        bal = spec["target"]
        for _ in pay_dates:  # walk backwards to find the starting balance
            bal = r2((bal + spec["payment"]) / (1 + r))
        opening = bal
        splits, running = [], opening
        for _ in pay_dates:
            interest = r2(running * r)
            principal = spec["payment"] - interest
            running -= principal
            splits.append((interest, principal))
        opening += spec["target"] - running  # absorb rounding cents so the end balance is exact
        loan = Loan(user_id=user.id, name=spec["name"], loan_type=spec["loan_type"], lender=spec["lender"],
                    original_amount=spec["original"], opening_balance=opening, current_balance=opening,
                    interest_rate=spec["rate"], monthly_payment=spec["payment"], due_day=spec["due_day"],
                    start_date=spec["start"], reminder_enabled=True, notes="Demo loan — fictional data.")
        db.add(loan)
        db.flush()
        for pay_date, (interest, principal) in zip(pay_dates, splits):
            t = Transaction(user_id=user.id, account_id=checking.id, category_id=debt_cat.id, type="expense",
                            amount=spec["payment"], description=f"{spec['name']} payment", date=pay_date,
                            payment_method="bank_transfer", is_recurring=True, recurrence="monthly",
                            source="loan_repayment")
            db.add(t)
            db.flush()
            db.add(LoanRepayment(user_id=user.id, loan_id=loan.id, account_id=checking.id, transaction_id=t.id,
                                 amount=spec["payment"], principal_amount=principal, interest_amount=interest,
                                 date=pay_date))
        db.flush()
        debt_svc.recalc_loan(db, loan)
        am = debt_svc.amortize(loan.current_balance, loan.interest_rate, loan.monthly_payment)
        if am["months"]:
            loan.expected_payoff_date = add_months(today, am["months"])

    # ------------------------------------------------------------------ derive opening balances so finals are exact
    db.flush()
    finals = {checking.id: D("4500.00"), hysave.id: D("3000.00"), goalsave.id: D("8500.00")}
    for acct in (checking, hysave, goalsave):
        rows = db.scalars(select(Transaction).where(Transaction.account_id == acct.id, Transaction.is_pending.is_(False)))
        posted = sum((ledger.signed_amount(t) for t in rows), D(0))
        acct.opening_balance = finals[acct.id] - posted
        ledger.recalc_account(db, acct.id)
    card_rows = db.scalars(select(Transaction).where(Transaction.credit_card_id == card.id))
    card.opening_balance = D("1000.00") + sum((ledger.signed_amount(t) for t in card_rows), D(0))
    ledger.recalc_card(db, card.id)

    # ------------------------------------------------------------------ goals & contributions
    goal_specs = [
        ("Emergency Fund", "emergency_fund", D("10000"), D("2000"), add_months(today, 24), D("300"),
         "3+ months of expenses for unexpected events."),
        ("Summer Vacation", "vacation", D("3000"), D("1500"), add_months(today, 10), D("150"),
         "Beach trip with friends next summer."),
        ("Buy a Car", "car", D("15000"), D("8000"), add_months(today, 12), D("400"),
         "Down payment and purchase of a reliable used car."),
    ]
    for name, gtype, target, current, tdate, monthly, desc in goal_specs:
        contribs = [day_in_month(m.year, m.month, 2) for m in months if day_in_month(m.year, m.month, 2) <= today]
        goal = FinancialGoal(user_id=user.id, name=name, goal_type=gtype, target_amount=target,
                             initial_amount=current - monthly * len(contribs), current_amount=current,
                             target_date=tdate, monthly_contribution=monthly, description=desc)
        db.add(goal)
        db.flush()
        for cd in contribs:
            db.add(GoalContribution(user_id=user.id, goal_id=goal.id, amount=monthly, date=cd, note="Monthly transfer to savings"))
        goals_svc.recalc_goal(db, goal)

    # ------------------------------------------------------------------ budgets for every month
    limits = {"Housing": 1500, "Groceries": 450, "Transportation": 275, "Shopping": 200, "Entertainment": 150,
              "Utilities": 200, "Subscriptions": 50, "Dining": 125, "Other": 100, "Debt Payments": 550}
    for m in months:
        b = Budget(user_id=user.id, year=m.year, month=m.month, name="Monthly budget")
        for cname, limit in limits.items():
            b.items.append(BudgetCategory(category_id=cat[cname].id, limit_amount=D(limit)))
        db.add(b)

    # ------------------------------------------------------------------ custom bill reminders
    def last_paid(day: int) -> date:
        cand = day_in_month(today.year, today.month, day)
        if cand > today:
            prev = add_months(cur_month, -1)
            cand = day_in_month(prev.year, prev.month, day)
        return cand

    for title, amount, day, cname in (("Rent — Maple Street Apartments", D("1500"), 1, "Housing"),
                                      ("City Power & Light", D("85"), 18, "Utilities"),
                                      ("FiberNet Internet", D("60"), 22, "Utilities"),
                                      ("TalkWave Mobile Phone Bill", D("20"), 26, "Utilities")):
        db.add(PaymentReminder(user_id=user.id, title=title, amount=amount, frequency="monthly", due_day=day,
                               paid_through=last_paid(day), category_id=cat[cname].id))
    db.flush()


if __name__ == "__main__":  # pragma: no cover
    import argparse

    from app.database.session import SessionLocal, init_db

    parser = argparse.ArgumentParser(description="Create or reset the FinPilot demo account.")
    parser.add_argument("--reset", action="store_true", help="Reset the demo account's data to the defaults.")
    args = parser.parse_args()
    init_db()
    with SessionLocal() as session:
        existing = session.scalar(select(User).where(User.email == get_settings().demo_email))
        if existing and args.reset:
            reset_demo_data(session, existing)
            print("Demo data reset.")
        elif existing:
            print("Demo user already exists. Use --reset to restore the sample data.")
        else:
            seed_demo_user(session)
            print("Demo user created.")
        session.commit()
    s = get_settings()
    print(f"Email: {s.demo_email}  Password: {s.demo_password}")
