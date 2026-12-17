"""Functional verification of the acceptance criteria."""
from datetime import date

import pytest

from app.utils.money import add_months

TODAY = date.today()


def cats(c):
    return {x["name"]: x["id"] for x in c.get("/api/transactions/categories").json()}


# ------------------------------------------------------------------ 1-2 auth & demo

def test_register_login_logout(client_factory):
    c = client_factory()
    r = c.post("/api/auth/register", json={"email": "auth@example.com", "full_name": "Auth Person", "password": "weak"})
    assert r.status_code == 422
    r = c.post("/api/auth/register", json={"email": "auth@example.com", "full_name": "Auth Person", "password": "Str0ngPass"})
    assert r.status_code == 201
    assert c.get("/api/auth/me").json()["email"] == "auth@example.com"
    assert c.post("/api/auth/register", json={"email": "AUTH@example.com", "full_name": "X Y", "password": "Str0ngPass"}).status_code == 409
    c.post("/api/auth/logout")
    assert c.get("/api/auth/me").status_code == 401
    assert c.post("/api/auth/login", json={"email": "auth@example.com", "password": "nope12345"}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "auth@example.com", "password": "Str0ngPass"}).status_code == 200
    assert c.get("/api/auth/me").status_code == 200


def test_password_change_invalidates_old_tokens(new_user, client_factory):
    c = new_user()
    email = c.get("/api/auth/me").json()["email"]
    tok = client_factory().post("/api/auth/token", data={"username": email, "password": "Password123"}).json()["access_token"]
    other = client_factory()
    assert other.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
    r = c.post("/api/users/me/password", json={"current_password": "Password123", "new_password": "NewPassw0rd"})
    assert r.status_code == 200
    assert other.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401
    assert c.get("/api/auth/me").status_code == 200  # current session re-issued


def test_demo_seed_is_consistent(demo):
    accts = {a["name"]: a for a in demo.get("/api/accounts").json()}
    assert accts["Everyday Checking"]["current_balance"] == 4500.00
    assert accts["High-Yield Savings"]["current_balance"] == 3000.00
    assert accts["Goals Savings"]["current_balance"] == 8500.00
    assert accts["Everyday Checking"]["available_balance"] < 4500.00  # pending gas purchase
    credit = demo.get("/api/credit/overview").json()
    card = credit["cards"][0]
    assert (card["credit_limit"], card["current_balance"], card["available_credit"], card["utilization"]) == (5000, 1000, 4000, 20.0)
    loans = {l["name"]: l for l in demo.get("/api/debts").json()["loans"]}
    assert loans["Student Loan"]["current_balance"] == 15000.00
    assert loans["Car Loan"]["current_balance"] == 8000.00
    goals = {g["name"]: g for g in demo.get("/api/goals").json()["goals"]}
    assert goals["Emergency Fund"]["current_amount"] == 2000
    assert goals["Summer Vacation"]["current_amount"] == 1500
    assert goals["Buy a Car"]["current_amount"] == 8000
    dash = demo.get("/api/dashboard").json()
    assert dash["summary"]["total_balance"] == 16000.00
    assert dash["summary"]["total_debt"] == 24000.00


# ------------------------------------------------------------------ 3-6 accounts, transactions, balances, budgets

def test_accounts_transactions_and_budget_flow(new_user):
    c = new_user()
    cid = cats(c)
    acct = c.post("/api/accounts", json={"name": "Checking", "account_type": "checking", "institution": "My Bank",
                                         "opening_balance": 1000}).json()
    sav = c.post("/api/accounts", json={"name": "Savings", "account_type": "savings", "institution": "My Bank",
                                        "opening_balance": 0}).json()
    assert acct["current_balance"] == 1000

    # budget for this month
    b = c.post("/api/budgets", json={"year": TODAY.year, "month": TODAY.month,
                                     "items": [{"category_id": cid["Groceries"], "limit_amount": 500}]})
    assert b.status_code == 201

    r = c.post("/api/transactions", json={"description": "Groceries", "amount": 350, "type": "expense",
                                          "category_id": cid["Groceries"], "date": TODAY.isoformat(), "account_id": acct["id"]})
    assert r.status_code == 201, r.text
    t = r.json()
    assert c.get(f"/api/accounts/{acct['id']}").json()["current_balance"] == 650

    month = c.get(f"/api/budgets/month?year={TODAY.year}&month={TODAY.month}").json()["budget"]
    g = month["items"][0]
    assert (g["spent"], g["remaining"], g["percent_used"]) == (350, 150, 70.0)

    # edit: amount change and account move, balance never double-applied
    c.patch(f"/api/transactions/{t['id']}", json={"amount": 400})
    c.patch(f"/api/transactions/{t['id']}", json={"amount": 400})
    assert c.get(f"/api/accounts/{acct['id']}").json()["current_balance"] == 600
    c.patch(f"/api/transactions/{t['id']}", json={"account_id": sav["id"]})
    assert c.get(f"/api/accounts/{acct['id']}").json()["current_balance"] == 1000
    assert c.get(f"/api/accounts/{sav['id']}").json()["current_balance"] == -400

    # wrong category type is rejected
    bad = c.post("/api/transactions", json={"description": "x", "amount": 1, "type": "income",
                                            "category_id": cid["Groceries"], "date": TODAY.isoformat(), "account_id": acct["id"]})
    assert bad.status_code == 422

    # budget exceeded status
    c.patch(f"/api/transactions/{t['id']}", json={"amount": 550})
    month = c.get(f"/api/budgets/month?year={TODAY.year}&month={TODAY.month}").json()["budget"]
    assert month["items"][0]["status"] == "exceeded"

    c.delete(f"/api/transactions/{t['id']}")
    assert c.get(f"/api/accounts/{sav['id']}").json()["current_balance"] == 0

    # transfers are not income/expense
    tr = c.post("/api/transactions/transfer", json={"from_account_id": acct["id"], "to_account_id": sav["id"],
                                                    "amount": 250, "date": TODAY.isoformat()})
    assert tr.status_code == 201
    assert c.get(f"/api/accounts/{acct['id']}").json()["current_balance"] == 750
    assert c.get(f"/api/accounts/{sav['id']}").json()["current_balance"] == 250
    dash = c.get("/api/dashboard").json()["summary"]
    assert dash["income"] == 0 and dash["expenses"] == 0
    c.delete(f"/api/transactions/{tr.json()[0]['id']}")
    assert c.get(f"/api/accounts/{sav['id']}").json()["current_balance"] == 0
    assert c.get(f"/api/accounts/{acct['id']}").json()["current_balance"] == 1000

    # list / search / filter
    c.post("/api/transactions", json={"description": "Monthly salary", "amount": 3000, "type": "income",
                                      "category_id": cid["Salary"], "date": TODAY.isoformat(), "account_id": acct["id"]})
    lst = c.get("/api/transactions?q=salary").json()
    assert lst["total"] == 1 and lst["totals"]["income"] == 3000
    assert c.get("/api/transactions?type=expense").json()["total"] == 0

    # account edit/delete
    assert c.patch(f"/api/accounts/{acct['id']}", json={"name": "Main Checking"}).json()["name"] == "Main Checking"
    assert c.delete(f"/api/accounts/{sav['id']}").status_code == 200
    assert len(c.get("/api/accounts").json()) == 1


# ------------------------------------------------------------------ 7 credit

def test_credit_utilization_and_payments(new_user):
    c = new_user()
    cid = cats(c)
    acct = c.post("/api/accounts", json={"name": "Chk", "account_type": "checking", "institution": "B", "opening_balance": 2000}).json()
    card = c.post("/api/credit/cards", json={"name": "Card", "issuer": "Bank", "credit_limit": 5000, "current_balance": 1000, "apr": 20}).json()
    assert (card["available_credit"], card["utilization"]) == (4000, 20.0)
    c.post("/api/transactions", json={"description": "Shoes", "amount": 500, "type": "expense", "category_id": cid["Shopping"],
                                      "date": TODAY.isoformat(), "credit_card_id": card["id"]})
    card = c.get(f"/api/credit/cards/{card['id']}").json()
    assert (card["current_balance"], card["utilization"]) == (1500, 30.0)
    over = c.post("/api/transactions", json={"description": "TV", "amount": 4000, "type": "expense", "category_id": cid["Shopping"],
                                             "date": TODAY.isoformat(), "credit_card_id": card["id"]})
    assert over.status_code == 400
    card = c.post(f"/api/credit/cards/{card['id']}/payments", json={"amount": 700, "date": TODAY.isoformat(), "account_id": acct["id"]}).json()
    assert card["current_balance"] == 800
    assert c.get(f"/api/accounts/{acct['id']}").json()["current_balance"] == 1300
    # payment transactions are locked in the Transactions module
    locked = c.get("/api/transactions?type=transfer").json()["items"][0]
    assert locked["is_locked"] and c.delete(f"/api/transactions/{locked['id']}").status_code == 409
    pay = c.get(f"/api/credit/cards/{card['id']}/payments").json()[0]
    c.delete(f"/api/credit/payments/{pay['id']}")
    assert c.get(f"/api/credit/cards/{card['id']}").json()["current_balance"] == 1500
    assert c.get(f"/api/accounts/{acct['id']}").json()["current_balance"] == 2000


# ------------------------------------------------------------------ 8 debt

def test_debt_repayment_updates_everything(new_user):
    c = new_user()
    acct = c.post("/api/accounts", json={"name": "Chk", "account_type": "checking", "institution": "B", "opening_balance": 5000}).json()
    loan = c.post("/api/debts", json={"name": "Car", "loan_type": "car", "original_amount": 20000, "current_balance": 12000,
                                      "interest_rate": 6, "monthly_payment": 400, "due_day": 10, "start_date": "2023-01-01"}).json()
    loan = c.post(f"/api/debts/{loan['id']}/repayments", json={"amount": 400, "date": TODAY.isoformat(), "account_id": acct["id"]}).json()
    # interest = 12000 * 6% / 12 = 60 -> principal 340
    assert loan["current_balance"] == 11660
    assert c.get(f"/api/accounts/{acct['id']}").json()["current_balance"] == 4600
    assert c.get("/api/dashboard").json()["summary"]["total_debt"] == 11660
    reps = c.get(f"/api/debts/{loan['id']}/repayments").json()
    assert (reps[0]["interest_amount"], reps[0]["principal_amount"]) == (60, 340)
    plan = c.get("/api/debts/plan?extra_payment=100").json()
    assert plan["plans"]["avalanche"]["completed"] and plan["plans"]["snowball"]["total_interest"] > 0
    c.delete(f"/api/debts/repayments/{reps[0]['id']}")
    assert c.get(f"/api/debts/{loan['id']}").json()["current_balance"] == 12000
    assert c.get(f"/api/accounts/{acct['id']}").json()["current_balance"] == 5000


# ------------------------------------------------------------------ 9 goals

def test_goal_contributions(new_user):
    c = new_user()
    target = add_months(TODAY, 12)
    g = c.post("/api/goals", json={"name": "Car", "goal_type": "car", "target_amount": 15000, "current_amount": 8000,
                                   "target_date": target.isoformat(), "monthly_contribution": 400}).json()
    assert g["remaining_amount"] == 7000 and g["required_monthly"] == 583.34 and g["status"] == "behind"
    g = c.post(f"/api/goals/{g['id']}/contributions", json={"amount": 1000, "date": TODAY.isoformat()}).json()
    assert g["current_amount"] == 9000 and g["progress_percent"] == 60.0
    assert c.get("/api/dashboard").json()["goals"]["saved"] == 9000
    contrib = c.get(f"/api/goals/{g['id']}/contributions").json()[0]
    c.delete(f"/api/goals/contributions/{contrib['id']}")
    assert c.get(f"/api/goals/{g['id']}").json()["current_amount"] == 8000


# ------------------------------------------------------------------ 12 assistant

def test_assistant_uses_user_data(demo):
    def ask(q):
        r = demo.post("/api/ai-assistant/chat", json={"message": q})
        assert r.status_code == 200, r.text
        return r.json()["reply"]

    dash = demo.get("/api/dashboard").json()["summary"]
    spent = ask("How much did I spend this month?")
    assert spent["intent"] == "spending"
    assert f"${dash['expenses']:,.2f}".replace(".00", "") in spent["content"] or f"${dash['expenses']:,.2f}" in spent["content"]
    assert "$16,000" in ask("How much money do I have across my accounts?")["content"]
    assert "$24,000" in ask("How much debt do I currently have?")["content"]
    assert ask("Explain credit utilization")["kind"] in ("educational", "mixed")
    assert "20.0%" in ask("What is my credit utilization?")["content"]
    assert ask("How does the debt snowball method work?")["intent"] == "education:snowball"
    assert ask("What is the difference between good and bad debt?")["intent"] == "education:good_bad_debt"
    assert "$834" in ask("I want to save $10,000 in one year. How much should I save every month?")["content"]
    for q in ["Where am I spending the most?", "Am I following my monthly budget?", "How can I save more money?",
              "What payments are coming up?", "Which expense category increased the most?", "What is my total income?",
              "How are my goals doing?", "When will I be debt-free?", "What is my financial health?", "asdf qwerty"]:
        assert ask(q)["content"]
    convs = demo.get("/api/ai-assistant/conversations").json()
    assert convs and demo.get(f"/api/ai-assistant/conversations/{convs[0]['id']}").json()["messages"]


def test_assistant_affordability_and_investment_scope(demo):
    def ask(q):
        return demo.post("/api/ai-assistant/chat", json={"message": q}).json()["reply"]

    small = ask("Can I afford a $300 jacket?")
    assert small["intent"] == "afford" and small["kind"] == "personal"
    assert "$4,500" in small["content"]  # checking only; savings accounts are excluded
    assert "looks affordable" in small["content"]
    assert "short" in ask("Can I afford a $9,000 trip?")["content"]
    assert ask("can i afford it")["kind"] == "general"
    for q in ["Should I buy Tesla stock?", "Is bitcoin a good investment?", "Which ETF should I pick?"]:
        reply = ask(q)
        assert reply["intent"] == "out_of_scope"
        assert "doesn't cover investments" in reply["content"]


def test_assistant_insufficient_data(new_user):
    c = new_user()
    reply = c.post("/api/ai-assistant/chat", json={"message": "How much did I spend this month?"}).json()["reply"]
    assert "don't have enough information" in reply["content"]


# ------------------------------------------------------------------ 13 isolation

def test_users_cannot_access_each_others_data(demo, new_user):
    other = new_user("Mallory")
    demo_acct = demo.get("/api/accounts").json()[0]
    demo_tx = demo.get("/api/transactions").json()["items"][0]
    demo_goal = demo.get("/api/goals").json()["goals"][0]
    demo_loan = demo.get("/api/debts").json()["loans"][0]
    assert other.get(f"/api/accounts/{demo_acct['id']}").status_code == 404
    assert other.patch(f"/api/accounts/{demo_acct['id']}", json={"name": "hacked"}).status_code == 404
    assert other.delete(f"/api/transactions/{demo_tx['id']}").status_code == 404
    assert other.get(f"/api/goals/{demo_goal['id']}").status_code == 404
    assert other.post(f"/api/debts/{demo_loan['id']}/repayments", json={"amount": 10, "date": TODAY.isoformat()}).status_code == 404
    assert other.get("/api/transactions").json()["total"] == 0
    assert other.get("/api/dashboard").json()["summary"]["total_balance"] == 0
    # Cannot attach own transaction to someone else's account
    cid = cats(other)
    r = other.post("/api/transactions", json={"description": "x", "amount": 5, "type": "expense", "category_id": cid["Other"],
                                              "date": TODAY.isoformat(), "account_id": demo_acct["id"]})
    assert r.status_code == 404
    assert demo.get(f"/api/accounts/{demo_acct['id']}").json()["name"] != "hacked"


def test_unauthenticated_requests_rejected(client_factory):
    c = client_factory()
    for path in ("/api/dashboard", "/api/accounts", "/api/transactions", "/api/goals", "/api/ai-assistant/conversations"):
        assert c.get(path).status_code == 401


def test_health_notifications_and_simulated_bank(demo):
    h = demo.get("/api/financial-health").json()
    assert h["is_illustrative"] and 0 <= h["score"] <= 100
    n = demo.get("/api/notifications").json()
    assert any(i["kind"] in ("budget_exceeded", "budget_warning") for i in n["items"])
    inst = demo.get("/api/accounts/institutions").json()
    r = demo.post("/api/accounts/connect-simulated", json={"institution_id": inst[0]["id"],
                                                         "account_template_id": inst[0]["accounts"][0]["id"], "consent": True})
    assert r.status_code == 201
    new = r.json()
    assert new["is_simulated_connection"] and new["current_balance"] == float(inst[0]["accounts"][0]["balance"])
    assert demo.delete(f"/api/accounts/{new['id']}").status_code == 200
    for period in ("month", "quarter", "year"):
        assert demo.get(f"/api/dashboard?period={period}").status_code == 200


def test_demo_reset_restores_data(demo):
    acct = [a for a in demo.get("/api/accounts").json() if a["name"] == "Everyday Checking"][0]
    demo.patch(f"/api/accounts/{acct['id']}", json={"name": "Renamed"})
    assert demo.post("/api/users/me/reset-demo").status_code == 200
    names = {a["name"] for a in demo.get("/api/accounts").json()}
    assert "Everyday Checking" in names and "Renamed" not in names
    assert demo.get("/api/dashboard").json()["summary"]["total_balance"] == 16000


# ------------------------------------------------------------------ export & admin

def _admin(client_factory):
    c = client_factory()
    r = c.post("/api/auth/login", json={"email": "admin@example.com", "password": "FinPilot@Admin1"})
    assert r.status_code == 200, r.text
    return c


def test_user_export_contains_only_own_data(demo, new_user):
    import io, zipfile
    from openpyxl import load_workbook

    other = new_user("Other Person")
    other.post("/api/accounts", json={"name": "Other Secret Account", "account_type": "checking",
                                      "institution_name": "Demo National Bank", "opening_balance": "100"})
    r = demo.get("/api/export/me?format=xlsx")
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    wb = load_workbook(io.BytesIO(r.content))
    assert {"users", "bank_accounts", "transactions"} <= set(wb.sheetnames)
    users = list(wb["users"].values)
    assert "password_hash" not in users[0] and len(users) == 2  # header + only me
    names = [row[2] for row in list(wb["bank_accounts"].values)[1:]]
    assert "Other Secret Account" not in " ".join(map(str, names))
    z = zipfile.ZipFile(io.BytesIO(demo.get("/api/export/me?format=csv").content))
    assert "transactions.csv" in z.namelist()


def test_admin_overview_and_export_are_admin_only(client_factory, demo):
    import io
    from openpyxl import load_workbook

    assert demo.get("/api/admin/overview").status_code == 403
    assert demo.get("/api/admin/export").status_code == 403
    admin = _admin(client_factory)
    assert admin.get("/api/auth/me").json()["is_admin"] is True
    ov = admin.get("/api/admin/overview").json()
    assert ov["database"]["engine"] == "SQLite"
    assert any(t["table"] == "transactions" and t["rows"] > 0 for t in ov["tables"])
    assert any(u["email"] == "demo@example.com" for u in ov["users"])
    wb = load_workbook(io.BytesIO(admin.get("/api/admin/export?format=xlsx").content))
    header = next(wb["users"].values)
    assert "password_hash" not in header and "token_version" not in header
    assert wb["users"].max_row >= 3  # header + demo + admin


# ------------------------------------------------------------------ Plaid Sandbox (fake Plaid API)

FAKE_ACCOUNTS = [
    {"account_id": "chk", "type": "depository", "subtype": "checking", "name": "Plaid Checking", "mask": "0000",
     "balances": {"current": 110, "available": 100}},
    {"account_id": "sav", "type": "depository", "subtype": "savings", "name": "Plaid Saving", "mask": "1111",
     "balances": {"current": 210}},
    {"account_id": "cc", "type": "credit", "subtype": "credit card", "name": "Plaid Credit Card", "mask": "3333",
     "balances": {"current": 410, "available": 1590, "limit": 2000}},
    {"account_id": "stu", "type": "loan", "subtype": "student", "name": "Plaid Student Loan", "mask": "7777",
     "balances": {"current": 65262}},
    {"account_id": "ira", "type": "investment", "subtype": "ira", "name": "Plaid IRA", "balances": {"current": 320}},
]
FAKE_LIABILITIES = {
    "credit": [{"account_id": "cc", "aprs": [{"apr_percentage": 15.24, "apr_type": "purchase_apr"}],
                "next_payment_due_date": "2026-12-20", "last_statement_issue_date": "2026-11-28"}],
    "student": [{"account_id": "stu", "interest_rate_percentage": 5.25, "minimum_payment_amount": 25,
                 "next_payment_due_date": "2026-12-15", "origination_date": "2013-08-01",
                 "origination_principal_amount": 25000, "loan_name": "Consolidation"}],
}


def _tx(tid, acct, amount, name, primary, detailed, day="2026-12-01"):
    return {"transaction_id": tid, "account_id": acct, "amount": amount, "name": name, "merchant_name": None,
            "date": day, "pending": False, "personal_finance_category": {"primary": primary, "detailed": detailed}}


FAKE_TXS = [
    _tx("t1", "chk", -1500, "ACME PAYROLL", "INCOME", "INCOME_WAGES"),
    _tx("t2", "chk", 82.5, "Whole Foods", "FOOD_AND_DRINK", "FOOD_AND_DRINK_GROCERIES"),
    _tx("t3", "chk", 300, "CREDIT CARD 3333 PAYMENT", "LOAN_PAYMENTS", "LOAN_PAYMENTS_CREDIT_CARD_PAYMENT"),
    _tx("t4", "cc", 45.2, "Uber", "TRANSPORTATION", "TRANSPORTATION_TAXIS_AND_RIDE_SHARES"),
    _tx("t5", "cc", -300, "PAYMENT THANK YOU", "LOAN_PAYMENTS", "LOAN_PAYMENTS_CREDIT_CARD_PAYMENT"),
    _tx("t6", "ira", 50, "Buy VTI", "TRANSFER_OUT", "TRANSFER_OUT_INVESTMENT"),
]


@pytest.fixture
def fake_plaid(monkeypatch):
    from app.services import plaid_client, plaid_sync

    calls = []

    def fake_call(path, body):
        calls.append(path)
        if path == "/link/token/create":
            return {"link_token": "link-sandbox-123"}
        if path == "/item/public_token/exchange":
            return {"access_token": "access-sandbox-SECRET-TOKEN", "item_id": "item-1"}
        if path == "/accounts/get":
            return {"accounts": FAKE_ACCOUNTS}
        if path == "/liabilities/get":
            return {"liabilities": FAKE_LIABILITIES}
        if path == "/transactions/sync":
            if body.get("cursor"):
                return {"added": [], "modified": [], "removed": [], "next_cursor": "c2", "has_more": False}
            return {"added": FAKE_TXS, "modified": [], "removed": [], "next_cursor": "c1", "has_more": False,
                    "transactions_update_status": "HISTORICAL_UPDATE_COMPLETE"}
        if path == "/item/remove":
            return {}
        raise AssertionError(path)

    monkeypatch.setattr(plaid_client, "enabled", lambda: True)
    monkeypatch.setattr(plaid_sync, "call", fake_call)
    return calls


def test_plaid_disabled_without_keys(new_user):
    c = new_user()
    assert c.get("/api/plaid/status").json()["enabled"] is False
    assert c.post("/api/plaid/link-token").status_code == 503


def test_plaid_link_fills_accounts_credit_debt_and_transactions(new_user, fake_plaid):
    c = new_user("Plaid Tester")
    assert c.get("/api/plaid/status").json()["test_credentials"]["username"] == "user_good"
    assert c.post("/api/plaid/link-token").json()["link_token"] == "link-sandbox-123"
    r = c.post("/api/plaid/exchange", json={"public_token": "public-sandbox-abc",
                                            "institution_id": "ins_109508", "institution_name": "First Platypus Bank"})
    assert r.status_code == 200, r.text
    imp = r.json()["imported"]
    assert (imp["accounts"], imp["credit_cards"], imp["loans"], imp["skipped"]) == (2, 1, 1, 1)
    assert imp["transactions_added"] == 5  # the IRA transaction is skipped
    assert "SECRET" not in r.text

    accts = {a["name"]: a for a in c.get("/api/accounts").json()}
    assert accts["Plaid Checking"]["current_balance"] == 110 and accts["Plaid Saving"]["current_balance"] == 210
    card = c.get("/api/credit/overview").json()["cards"][0]
    assert card["current_balance"] == 410 and card["credit_limit"] == 2000 and card["apr"] == 15.24
    loan = c.get("/api/debts").json()["loans"][0]
    assert loan["current_balance"] == 65262 and loan["interest_rate"] == 5.25 and loan["loan_type"] == "student"

    txs = {t["description"]: t for t in c.get("/api/transactions?page_size=50").json()["items"]}
    assert txs["ACME PAYROLL"]["type"] == "income" and txs["ACME PAYROLL"]["category_name"] == "Salary"
    assert txs["Whole Foods"]["category_name"] == "Groceries"
    assert txs["CREDIT CARD 3333 PAYMENT"]["type"] == "transfer_out"  # not counted as spending
    assert txs["Uber"]["category_name"] == "Transportation"

    # re-linking the same bank is refused; sync is idempotent
    again = c.post("/api/plaid/exchange", json={"public_token": "public-sandbox-xyz", "institution_id": "ins_109508"})
    assert again.status_code == 409
    item = c.get("/api/plaid/items").json()[0]
    assert item["accounts"] == 2 and item["transactions"] == 5
    s = c.post(f"/api/plaid/items/{item['id']}/sync").json()
    assert s["imported"]["transactions_added"] == 0
    assert {a["name"]: a for a in c.get("/api/accounts").json()}["Plaid Checking"]["current_balance"] == 110

    # unlink keeps the data
    assert c.delete(f"/api/plaid/items/{item['id']}").status_code == 200
    assert c.get("/api/plaid/items").json() == []
    assert len(c.get("/api/accounts").json()) == 2


def test_plaid_token_is_encrypted_and_never_exported(new_user, fake_plaid):
    import io
    from openpyxl import load_workbook
    from app.database.session import SessionLocal
    from app.models import PlaidItem

    c = new_user()
    c.post("/api/plaid/exchange", json={"public_token": "public-sandbox-abc", "institution_id": "ins_x"})
    with SessionLocal() as db:
        stored = db.query(PlaidItem).filter(PlaidItem.item_id == "item-1").first().access_token_enc
    assert "SECRET" not in stored
    wb = load_workbook(io.BytesIO(c.get("/api/export/me?format=xlsx").content))
    header = next(wb["plaid_items"].values)
    assert "access_token_enc" not in header and "cursor" not in header


def test_concurrent_first_load_does_not_fail_on_duplicate_alerts(demo):
    """Dashboard and notifications load in parallel; on a fresh database both create the same alerts."""
    from sqlalchemy import delete, func, select

    from app.database.session import SessionLocal
    from app.models import FinancialInsight, User
    from app.services import insights

    with SessionLocal() as first, SessionLocal() as second:
        user = first.scalar(select(User).where(User.email == "demo@example.com"))
        first.execute(delete(FinancialInsight).where(FinancialInsight.user_id == user.id))
        first.commit()
        read = first.scalars

        def read_then_lose_race(stmt, *a, **k):
            rows = list(read(stmt, *a, **k))
            if "financial_insights" in str(stmt):  # the other request commits right after our read
                insights.refresh_notifications(second, second.get(User, user.id))
                second.commit()
            return rows

        first.scalars = read_then_lose_race
        insights.refresh_notifications(first, user)
        first.commit()
        keys = read(select(FinancialInsight.key).where(FinancialInsight.user_id == user.id)).all()
        assert keys and len(keys) == len(set(keys))
