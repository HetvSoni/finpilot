"""Predefined financial-education knowledge. General information only; it is
always labelled as educational (not personalised advice)."""
from __future__ import annotations

import re

TOPICS: dict[str, dict] = {
    "credit_utilization": {
        "title": "Credit utilization",
        "patterns": [r"credit utili[sz]ation", r"\butili[sz]ation\b", r"utili[sz]ation ratio"],
        "text": (
            "**Credit utilization** is the percentage of your available credit that you're currently using.\n\n"
            "Formula: utilization = card balance ÷ credit limit × 100.\n\n"
            "Example: with a $5,000 limit and a $1,000 balance, utilization is 20%.\n\n"
            "- Under **10%** is generally considered excellent.\n"
            "- Under **30%** is a common guideline.\n"
            "- High utilization can lower credit scores because it suggests heavy reliance on borrowed money."
        ),
    },
    "credit_score": {
        "title": "Credit score",
        "patterns": [r"credit score", r"\bfico\b", r"credit rating"],
        "text": (
            "A **credit score** is a number (commonly 300–850) that lenders use to estimate how likely you are to repay borrowed money.\n\n"
            "The main factors are usually:\n"
            "- **Payment history** — paying on time matters most.\n"
            "- **Credit utilization** — how much of your limits you use.\n"
            "- **Length of credit history**, **credit mix**, and **new credit inquiries**.\n\n"
            "FinPilot only shows a *simulated* demo score — it does not connect to any credit bureau."
        ),
    },
    "apr": {
        "title": "APR and interest rates",
        "patterns": [r"\bapr\b", r"annual percentage rate", r"interest rate"],
        "text": (
            "**APR (annual percentage rate)** is the yearly cost of borrowing, expressed as a percentage.\n\n"
            "For monthly estimates, divide by 12: a 24% APR is about 2% interest per month.\n\n"
            "Example: carrying a $1,000 card balance at 24% APR costs roughly $20 in interest for one month."
        ),
    },
    "compound_interest": {
        "title": "Compound interest",
        "patterns": [r"compound(ing)? interest", r"\bcompounding\b"],
        "text": (
            "**Compound interest** means you earn (or pay) interest on previous interest, not just on the original amount.\n\n"
            "It works *for* you in savings accounts and *against* you on debts like credit cards — which is why paying "
            "down high-interest balances early saves money."
        ),
    },
    "snowball": {
        "title": "Debt snowball method",
        "patterns": [r"snowball"],
        "text": (
            "The **debt snowball method** works like this:\n"
            "- Make the minimum payment on every debt.\n"
            "- Put any extra money toward the debt with the **smallest balance**.\n"
            "- When it's paid off, roll that payment into the next-smallest debt.\n\n"
            "Its strength is motivation: you get quick wins as small debts disappear. "
            "It may cost a little more interest than the avalanche method."
        ),
    },
    "avalanche": {
        "title": "Debt avalanche method",
        "patterns": [r"avalanche"],
        "text": (
            "The **debt avalanche method** works like this:\n"
            "- Make the minimum payment on every debt.\n"
            "- Put any extra money toward the debt with the **highest interest rate**.\n"
            "- When it's paid off, move to the next-highest rate.\n\n"
            "Mathematically this usually minimizes the total interest you pay."
        ),
    },
    "good_bad_debt": {
        "title": "Good debt vs. bad debt",
        "patterns": [r"good (and|vs\.?|versus|or) bad debt", r"bad debt", r"good debt"],
        "text": (
            "People often describe debt as **\"good\"** or **\"bad\"**:\n"
            "- **Good debt** typically has a reasonable interest rate and helps build long-term value or income — "
            "for example a sensible student loan or a mortgage you can afford.\n"
            "- **Bad debt** usually carries high interest and pays for things that lose value quickly — "
            "for example a revolving credit card balance used for everyday spending.\n\n"
            "Even \"good\" debt becomes a problem if the payments don't fit your budget, so affordability matters most."
        ),
    },
    "emergency_fund": {
        "title": "Emergency fund",
        "patterns": [r"emergency fund", r"rainy day fund", r"emergency savings"],
        "text": (
            "An **emergency fund** is money set aside for unexpected costs — a job loss, car repair or medical bill.\n\n"
            "A common guideline is **3–6 months of essential expenses**, kept somewhere easy to access, such as a savings account. "
            "It helps you avoid putting emergencies on a credit card."
        ),
    },
    "budgeting": {
        "title": "Budgeting and the 50/30/20 rule",
        "patterns": [r"50/30/20", r"50-30-20", r"what is (a )?budget", r"how (do i|to) (make|create|start) a budget", r"budgeting"],
        "text": (
            "**Budgeting** means deciding in advance how much you'll spend in each category, then tracking whether you stick to it.\n\n"
            "A popular starting point is the **50/30/20 rule**:\n"
            "- **50%** of take-home pay for needs (housing, groceries, utilities, minimum debt payments)\n"
            "- **30%** for wants (dining, shopping, entertainment)\n"
            "- **20%** for savings and extra debt payments\n\n"
            "It's a guideline, not a law — adjust it to your situation."
        ),
    },
    "savings_rate": {
        "title": "Savings rate",
        "patterns": [r"savings rate", r"saving rate"],
        "text": (
            "Your **savings rate** is the share of your income you don't spend.\n\n"
            "Formula: (income − expenses) ÷ income × 100.\n\n"
            "Many planners suggest aiming for **20%**, but any positive savings rate is progress."
        ),
    },
    "dti": {
        "title": "Debt-to-income ratio",
        "patterns": [r"debt[- ]to[- ]income", r"\bdti\b"],
        "text": (
            "Your **debt-to-income (DTI) ratio** compares monthly debt payments with monthly income.\n\n"
            "Formula: monthly debt payments ÷ monthly gross income × 100.\n\n"
            "Lenders often prefer a DTI below **36%**. A lower ratio means more of your income is free for other things."
        ),
    },
    "net_worth": {
        "title": "Net worth",
        "patterns": [r"what is net worth", r"net worth mean", r"explain net worth", r"define net worth"],
        "text": (
            "**Net worth** = everything you own (assets) − everything you owe (liabilities).\n\n"
            "In FinPilot that means your bank account balances minus credit card balances and loans. "
            "Watching it grow over time is a simple way to track overall financial progress."
        ),
    },
    "minimum_payment": {
        "title": "Minimum payments",
        "patterns": [r"minimum payment", r"min payment"],
        "text": (
            "A **minimum payment** is the smallest amount you must pay on a card each month to stay in good standing.\n\n"
            "Paying only the minimum avoids late fees, but the remaining balance keeps accruing interest — so it can take years "
            "to clear the debt. Paying in full each month avoids card interest entirely."
        ),
    },
    "amortization": {
        "title": "Loan amortization",
        "patterns": [r"amorti[sz]ation", r"how (do|does) (a )?loan payments? work", r"principal and interest"],
        "text": (
            "**Amortization** is how a loan is paid down over time with fixed payments.\n\n"
            "Each payment covers that month's **interest** first, and the rest reduces the **principal** (the amount you owe). "
            "Early on more goes to interest; as the balance shrinks, more of each payment goes to principal."
        ),
    },
    "checking_vs_savings": {
        "title": "Checking vs. savings accounts",
        "patterns": [r"checking (vs\.?|versus|and|or) savings", r"difference between (a )?checking", r"savings account vs"],
        "text": (
            "- A **checking account** is for everyday spending: debit cards, bills and transfers. It usually pays little or no interest.\n"
            "- A **savings account** is for money you're setting aside. It typically earns interest and is meant for fewer withdrawals.\n\n"
            "Keeping your emergency fund in savings makes it easy to reach but separate from daily spending."
        ),
    },
    "fixed_variable": {
        "title": "Fixed vs. variable expenses",
        "patterns": [r"fixed (vs\.?|versus|and|or) variable", r"variable expenses?", r"fixed expenses?", r"discretionary"],
        "text": (
            "- **Fixed expenses** stay roughly the same each month — rent, loan payments, subscriptions.\n"
            "- **Variable expenses** change month to month — groceries, dining, shopping, entertainment.\n\n"
            "Variable, discretionary categories are usually the easiest place to find savings."
        ),
    },
}


def match_topic(text: str) -> str | None:
    for key, topic in TOPICS.items():
        for pattern in topic["patterns"]:
            if re.search(pattern, text):
                return key
    return None
