"""FinPilot rule-based financial assistant.

Pipeline for every message:
  1. normalise the text and extract entities (time period, categories, goals,
     amounts, durations);
  2. classify the intent with weighted keyword patterns (or match an education topic);
  3. call the handler, which reads ONLY the authenticated user's records through
     the shared analytics / domain services (all maths stays in the backend);
  4. return a plain-language answer plus the figures used, the data sources and
     follow-up suggestions.

The assistant never invents figures: if the data needed is missing it says so.
It never initiates payments or transfers.
"""
from __future__ import annotations

import calendar
import math
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import BankAccount, CreditCard, FinancialGoal, Loan, Transaction, TransactionCategory, User
from app.services import analytics, budgets, credit as credit_svc, debt as debt_svc, goals as goals_svc, health
from app.services.assistant.knowledge import TOPICS, match_topic
from app.services.reminders import upcoming_payments
from app.utils.money import ZERO, add_months, f2, fmt_money, month_bounds, pct

DISCLAIMER_EDU = "General financial education, not personalised advice."
DISCLAIMER_EST = "Estimates are based on your recorded data and simple assumptions; actual results can differ."

DEFAULT_SUGGESTIONS = [
    "How much did I spend this month?",
    "Where am I spending the most?",
    "Am I following my monthly budget?",
    "What payments are coming up?",
    "How can I save more money?",
    "How much debt do I currently have?",
]


@dataclass
class Reply:
    content: str
    intent: str
    kind: str = "personal"  # personal | educational | mixed | general
    cards: list[dict] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    disclaimer: str | None = None

    def as_dict(self) -> dict:
        return {
            "content": self.content, "intent": self.intent, "kind": self.kind, "cards": self.cards,
            "sources": self.sources, "suggestions": self.suggestions[:4], "disclaimer": self.disclaimer,
        }


def m(v) -> str:
    """Money for prose: no cents for large round values."""
    v = Decimal(str(v))
    if v == v.to_integral_value():
        return f"{'-' if v < 0 else ''}${abs(v):,.0f}"
    return fmt_money(v)


def _short(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%b} {d.day}"


def card(label: str, value, tone: str = "neutral", money: bool = True) -> dict:
    return {"label": label, "value": m(value) if money else str(value), "tone": tone}


# =========================================================================== entity extraction

MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
MONTHS["sept"] = 9
WORD_NUMBERS = {"one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "eighteen": 18, "twenty": 20,
                "twenty-four": 24, "thirty-six": 36}


@dataclass
class TimeRange:
    start: date
    end: date
    label: str
    kind: str  # month | quarter | year | range
    explicit: bool = False

    @property
    def effective_end(self) -> date:
        return min(self.end, date.today())


def parse_period(text: str, today: date) -> TimeRange:
    def month_range(y, mo, label, explicit=True):
        s, e = month_bounds(y, mo)
        return TimeRange(s, e, label, "month", explicit)

    if re.search(r"\b(last|previous|past) month\b", text):
        p = add_months(date(today.year, today.month, 1), -1)
        return month_range(p.year, p.month, "last month")
    mm = re.search(r"\b(?:last|past|previous) (\d+|two|three|four|five|six|twelve) months\b", text)
    if mm:
        n = int(mm.group(1)) if mm.group(1).isdigit() else WORD_NUMBERS[mm.group(1)]
        n = max(1, min(n, 24))
        start = add_months(date(today.year, today.month, 1), -n)
        end = date(today.year, today.month, 1) - timedelta(days=1)
        return TimeRange(start, end, f"over the last {n} complete months", "range", True)
    if re.search(r"\b(this|current) year\b|\byear to date\b|\bytd\b|\bso far this year\b", text):
        return TimeRange(date(today.year, 1, 1), date(today.year, 12, 31), f"so far in {today.year}", "year", True)
    if re.search(r"\blast year\b", text):
        y = today.year - 1
        return TimeRange(date(y, 1, 1), date(y, 12, 31), f"in {y}", "year", True)
    if re.search(r"\b(this|current) quarter\b", text):
        p = analytics.period_for("quarter", today)
        return TimeRange(p.start, p.end, f"this quarter ({p.label})", "quarter", True)
    if re.search(r"\b(this|past|last) week\b|\blast 7 days\b", text):
        return TimeRange(today - timedelta(days=6), today, "over the last 7 days", "range", True)
    if re.search(r"\btoday\b", text):
        return TimeRange(today, today, "today", "range", True)
    for name, num in MONTHS.items():
        pattern = rf"\b(?:in|during|for|of)\s+{name}\b" if name == "may" else rf"\b{name}\b"
        if re.search(pattern, text):
            ym = re.search(rf"{name}\s+(20\d\d)", text)
            y = int(ym.group(1)) if ym else (today.year if num <= today.month else today.year - 1)
            return month_range(y, num, f"in {calendar.month_name[num]} {y}")
    explicit = bool(re.search(r"\bthis month\b|\bso far\b", text))
    s, e = month_bounds(today.year, today.month)
    return TimeRange(s, e, "this month", "month", explicit)


CATEGORY_SYNONYMS = {
    "Housing": [r"\brent\b", r"\bhousing\b", r"\bmortgage\b"],
    "Groceries": [r"\bgrocer(y|ies)\b", r"\bsupermarket\b", r"\bfood\b"],
    "Dining": [r"\bdining\b", r"\brestaurants?\b", r"\beating out\b", r"\btakeout\b", r"\bcoffee\b", r"\bfood\b"],
    "Transportation": [r"\btransport(ation)?\b", r"\bgas\b", r"\bfuel\b", r"\bcommut", r"\brideshare\b", r"\btransit\b"],
    "Shopping": [r"\bshopping\b", r"\bclothes\b", r"\bclothing\b"],
    "Entertainment": [r"\bentertainment\b", r"\bmovies?\b", r"\bconcerts?\b"],
    "Utilities": [r"\butilit(y|ies)\b", r"\belectric(ity)?\b", r"\binternet\b", r"\bwater bill\b", r"\bphone bill\b"],
    "Subscriptions": [r"\bsubscriptions?\b", r"\bstreaming\b"],
    "Healthcare": [r"\bhealth ?care\b", r"\bmedical\b", r"\bdoctor\b", r"\bpharmacy\b"],
    "Education": [r"\beducation\b", r"\btuition\b", r"\bcourses?\b"],
    "Travel": [r"\btravel\b", r"\bflights?\b", r"\bhotels?\b"],
    "Debt Payments": [r"\bloan payments?\b", r"\bdebt payments?\b"],
    "Salary": [r"\bsalary\b", r"\bpaycheck\b"],
    "Freelance": [r"\bfreelanc"],
}


def find_categories(text: str, categories: list[TransactionCategory]) -> list[TransactionCategory]:
    found = []
    by_name = {c.name.lower(): c for c in categories}
    for name, patterns in CATEGORY_SYNONYMS.items():
        if any(re.search(p, text) for p in patterns):
            c = by_name.get(name.lower())
            if c and c not in found:
                found.append(c)
    for c in categories:  # user-defined categories by exact name
        if c.user_id is not None and re.search(rf"\b{re.escape(c.name.lower())}\b", text) and c not in found:
            found.append(c)
    return found


def find_goal(text: str, goals: list[FinancialGoal]) -> FinancialGoal | None:
    best, best_score = None, 0
    for g in goals:
        words = [w for w in re.findall(r"[a-z]+", g.name.lower()) if len(w) > 2 and w not in {"fund", "the", "for", "goal", "savings", "buy"}]
        aliases = {"car": ["car", "vehicle", "auto"], "vacation": ["vacation", "trip", "holiday"],
                   "emergency": ["emergency", "rainy"], "house": ["house", "home", "down payment"],
                   "education": ["education", "college", "school"]}.get(g.goal_type.split("_")[0], [])
        score = sum(2 for w in words if re.search(rf"\b{w}", text)) + sum(1 for a in aliases if a in text)
        if score > best_score:
            best, best_score = g, score
    return best


def parse_amount(text: str) -> Decimal | None:
    mt = re.search(r"\$\s?([\d,]+(?:\.\d{1,2})?)\s*(k|thousand)?\b", text) or re.search(
        r"\b([\d,]+(?:\.\d{1,2})?)\s*(k|thousand|dollars|usd)\b", text)
    if not mt:
        return None
    value = Decimal(mt.group(1).replace(",", ""))
    if mt.group(2) in ("k", "thousand"):
        value *= 1000
    return value


def parse_duration_months(text: str) -> int | None:
    mt = re.search(r"\b(\d+|one|a|an|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|eighteen|twenty-four)\s+(years?|months?)\b", text)
    if not mt:
        mt2 = re.search(r"\bby (next year|the end of (the|this) year)\b", text)
        if mt2:
            today = date.today()
            return max(1, 12 - today.month + (12 if "next" in mt2.group(1) else 0))
        return None
    n = int(mt.group(1)) if mt.group(1).isdigit() else WORD_NUMBERS.get(mt.group(1), 1)
    return n * 12 if mt.group(2).startswith("year") else n


# =========================================================================== intent classification

INTENTS: dict[str, list[tuple[str, int]]] = {
    "greeting": [(r"^(hi|hello|hey|good (morning|afternoon|evening))\b", 3)],
    "help": [(r"what can you do", 4), (r"^help\b", 4), (r"how do(es)? (you|this) work", 2), (r"what (questions|can i ask)", 4)],
    "afford": [(r"\bafford\b", 5), (r"can i (buy|spend|purchase)\b", 3), (r"enough (money|cash) (for|to buy)", 4)],
    "goal_calc": [(r"\bsave\b.*\b(in|within|over|by)\b.*\b(months?|years?)\b", 3), (r"how much (should|do) i (need to )?save (every|each|per|a) month", 3)],
    "goal_status": [(r"\bgoals?\b", 3), (r"reach my", 2), (r"on track .*(goal|save)", 2), (r"how close", 2)],
    "upcoming": [(r"\bupcoming\b", 4), (r"\bdue\b", 3), (r"payments? (are )?(coming|due)", 4), (r"next payments?", 4), (r"\bbills?\b", 2), (r"what do i (need to )?pay", 3)],
    "budget": [(r"\bbudgets?\b", 4), (r"over ?spend", 3), (r"over budget", 3), (r"stick(ing)? to", 1)],
    "save_more": [(r"save more", 5), (r"how (can|could|do) i save", 4), (r"\bcut (back|down)\b", 3), (r"reduce (my )?(spending|expenses)", 4), (r"potentially save", 4), (r"where can i save", 4), (r"spend less", 3), (r"tips", 1)],
    "category_change": [(r"\bincreas(e|ed)\b", 3), (r"\bwent up\b", 3), (r"\bgrew\b", 2), (r"compared (to|with) last month", 3), (r"\bchanged?\b", 1), (r"\bdecreas(e|ed)\b", 2)],
    "top_categories": [(r"spend(ing)? the most", 5), (r"\bwhere\b.*\b(money|spend|spending)\b", 4), (r"biggest (expense|spending|categor)", 5), (r"top (categor|expense)", 5), (r"largest (expense )?categor", 5), (r"most money", 3), (r"breakdown", 3)],
    "spending": [(r"\bspen[dt]\b", 3), (r"\bspending\b", 2), (r"\bexpenses?\b", 2), (r"\bcost me\b", 2), (r"\bpaid for\b", 1)],
    "income": [(r"\bincome\b", 3), (r"\bearn(ed|ings)?\b", 3), (r"\bmade\b", 1), (r"\bsalary\b", 2), (r"\bget paid\b", 2)],
    "savings": [(r"how much (did|have) i save", 5), (r"\bsavings rate\b", 3), (r"\bnet (cash ?flow|income)\b", 4), (r"\bdid i save\b", 4), (r"left over", 3), (r"\bsurplus\b", 3)],
    "balances": [(r"\bbalances?\b", 2), (r"how much (money|cash) do i have", 5), (r"\bacross (all )?my accounts\b", 4), (r"\bmy accounts?\b", 2), (r"\bchecking\b", 2), (r"\bsavings accounts?\b", 2), (r"\bcash\b", 1)],
    "debt": [(r"\bdebts?\b", 3), (r"\bowe\b", 4), (r"\bloans?\b", 3), (r"\boutstanding\b", 2), (r"\bstudent loan\b", 2), (r"\bcar loan\b", 2)],
    "debt_plan": [(r"pay ?off", 3), (r"debt[- ]free", 5), (r"\bsnowball\b", 2), (r"\bavalanche\b", 2), (r"get out of debt", 5), (r"which debt", 4), (r"faster", 1)],
    "credit": [(r"credit cards?", 3), (r"\butili[sz]ation\b", 3), (r"available credit", 4), (r"credit limit", 4), (r"credit score", 3)],
    "health": [(r"financial health", 5), (r"how am i doing", 5), (r"overall (financial )?(situation|picture|position)", 4), (r"health score", 5), (r"\bsummary\b", 2), (r"overview", 2)],
    "transactions": [(r"\blargest\b.*\b(purchase|transaction|expense)s?\b", 5), (r"\bbiggest\b.*\b(purchase|transaction)s?\b", 5), (r"recent transactions", 5), (r"last (few )?(transactions|purchases)", 4)],
    "net_worth": [(r"\bnet worth\b", 4), (r"\bworth\b", 1)],
}
PRIORITY = ["afford", "goal_calc", "debt_plan", "save_more", "category_change", "top_categories", "transactions", "upcoming",
            "budget", "savings", "net_worth", "health", "credit", "debt", "goal_status", "income", "spending",
            "balances", "help", "greeting"]

STRONG_EXPLAIN_CUE = re.compile(r"\b(explain|meaning|mean|define|definition|how does|how do .* work|difference between|tell me about|what does)\b")
INVESTMENT_CUE = re.compile(
    r"\b(stocks?|shares|crypto(currenc(y|ies))?|bitcoin|ethereum|etfs?|mutual funds?|index funds?|bonds?|brokerage|"
    r"portfolio|invest(ing|ment|ments|or|ors)?|dividends?|day trad(e|ing)|options trading)\b")
PERSONAL_CUE = re.compile(r"\b(my|i|me|mine|i'm|am i|do i|did i|have i)\b")


def classify(text: str) -> tuple[str | None, dict[str, int]]:
    scores = {}
    for intent, patterns in INTENTS.items():
        s = sum(w for p, w in patterns if re.search(p, text))
        if s:
            scores[intent] = s
    if not scores:
        return None, scores
    best = max(scores.values())
    for intent in PRIORITY:
        if scores.get(intent) == best:
            return intent, scores
    return max(scores, key=scores.get), scores


# =========================================================================== the assistant

class FinancialAssistant:
    def __init__(self, db: Session, user: User, today: date | None = None):
        self.db = db
        self.user = user
        self.today = today or date.today()
        self._categories: list[TransactionCategory] | None = None

    # ---- shared data access (always scoped to self.user.id)
    @property
    def categories(self) -> list[TransactionCategory]:
        if self._categories is None:
            self._categories = list(self.db.scalars(select(TransactionCategory).where(
                or_(TransactionCategory.user_id.is_(None), TransactionCategory.user_id == self.user.id))))
        return self._categories

    def goals(self) -> list[FinancialGoal]:
        return list(self.db.scalars(select(FinancialGoal).where(FinancialGoal.user_id == self.user.id)))

    def has_transactions(self) -> bool:
        return self.db.scalar(select(Transaction.id).where(Transaction.user_id == self.user.id).limit(1)) is not None

    def range_text(self, tr: TimeRange) -> str:
        end = tr.effective_end
        if tr.start == end:
            return f"{tr.start:%b} {tr.start.day}, {tr.start.year}"
        return f"{tr.start:%b} {tr.start.day} – {end:%b} {end.day}, {end.year}"

    # ---- entry point
    def answer(self, message: str) -> Reply:
        text = " ".join(message.lower().strip().split())
        text = text.replace("’", "'")
        if not text:
            return self.help()
        if INVESTMENT_CUE.search(text):
            return self.investment_out_of_scope()
        topic = match_topic(text)
        intent, scores = classify(text)
        strong_explain = bool(STRONG_EXPLAIN_CUE.search(text))
        personal = bool(PERSONAL_CUE.search(text))

        # "Explain credit utilization" / "What is credit utilization?" -> education (+ personal note);
        # "What is my credit utilization?" -> the personal handler.
        if topic and (strong_explain or not personal or not intent):
            return self.education(topic)
        if intent is None:
            if topic:
                return self.education(topic)
            return self.fallback()

        handler = getattr(self, f"h_{intent}")
        return handler(text)

    # =================================================================== handlers

    def h_greeting(self, text: str) -> Reply:
        first = self.user.full_name.split()[0] if self.user.full_name else "there"
        return Reply(
            f"Hi {first}! I'm your FinPilot assistant. I can answer questions about your spending, budgets, "
            "accounts, credit cards, debts and savings goals using your own records, and explain financial terms in plain language.",
            "greeting", "general", suggestions=DEFAULT_SUGGESTIONS[:4])

    def help(self) -> Reply:
        return Reply(
            "Here's what I can help with:\n"
            "- **Spending & income** — \"How much did I spend last month?\", \"What's my income this year?\"\n"
            "- **Categories** — \"Where am I spending the most?\", \"How much did I spend on dining?\"\n"
            "- **Budgets** — \"Am I following my budget?\"\n"
            "- **Accounts & net worth** — \"How much money do I have across my accounts?\"\n"
            "- **Credit & debt** — \"What's my credit utilization?\", \"When will I be debt-free?\"\n"
            "- **Goals** — \"How much do I need to save each month for my car?\"\n"
            "- **Learning** — \"Explain the debt avalanche method\", \"What is good vs. bad debt?\"\n\n"
            "I only use the data recorded in your FinPilot account, I can't move money or make payments, "
            "and my answers are information — the decisions are always yours.",
            "help", "general", suggestions=DEFAULT_SUGGESTIONS)

    def h_help(self, text: str) -> Reply:
        return self.help()

    def fallback(self) -> Reply:
        return Reply(
            "I'm not sure I understood that. I can answer questions about your spending, income, budgets, accounts, "
            "credit cards, debts and savings goals, or explain financial terms. Try one of the suggestions below.",
            "unknown", "general", suggestions=DEFAULT_SUGGESTIONS)

    def investment_out_of_scope(self) -> Reply:
        return Reply(
            "FinPilot doesn't cover investments, so I can't give information or recommendations about stocks, crypto, "
            "funds, bonds or portfolios. For investment decisions, consider a licensed financial professional.\n\n"
            "I can help with everyday money management: your spending, budgets, savings goals, credit cards and debt payoff.",
            "out_of_scope", "general", suggestions=["How can I save more money?", "How are my savings goals doing?",
                                                    "When will I be debt-free?"])

    def h_afford(self, text: str) -> Reply:
        amount = parse_amount(text)
        if amount is None or amount <= 0:
            if re.search(r"\bgoals?\b", text):
                return self.h_goal_status(text)
            return Reply("Tell me the price and I'll check it against your accounts and recent cash flow, for example "
                         "\"Can I afford a $1,200 purchase?\"", "afford", "general",
                         suggestions=["Can I afford a $500 purchase?", "Can I afford my savings goals?"])
        avg = analytics.average_monthly_cashflow(self.db, self.user.id, self.today, 3)
        pos = analytics.balance_totals(self.db, self.user.id)
        if avg["months"] == 0 and pos["account_count"] == 0:
            return self.no_data("afford", "accounts or transactions", "Accounts")
        spendable = pos["cash"] - pos["savings"]  # all bank accounts except savings (checking + cash)
        upcoming = upcoming_payments(self.db, self.user.id, self.today, 30)
        bills = sum((Decimal(str(u["amount"])) for u in upcoming if u["amount"] is not None), ZERO)
        left = spendable - bills - amount
        surplus = avg["net"]
        parts = [f"You have **{m(spendable)}** in checking and cash accounts, and **{m(bills)}** in payments due over "
                 f"the next 30 days."]
        if left >= 0 and surplus > 0 and amount <= surplus:
            verdict, tone = "looks affordable", "positive"
            parts.append(f"After those bills, a {m(amount)} purchase would leave about **{m(left)}**, and it's within your "
                         f"recent average monthly surplus of {m(surplus)}, so it {verdict} without touching savings.")
        elif left >= 0:
            verdict, tone = "is possible but would stretch your budget", "warning"
            extra = (f" It's more than your recent average monthly surplus of {m(surplus)}, so you'd be dipping into your buffer."
                     if surplus > 0 else " Your spending has recently exceeded your income, so this would reduce your cushion.")
            parts.append(f"After those bills, a {m(amount)} purchase would leave about **{m(left)}**, so it {verdict}.{extra}")
        else:
            verdict, tone = "would not fit right now", "negative"
            parts.append(f"A {m(amount)} purchase would leave you **{m(-left)} short** after upcoming bills, so it {verdict} "
                         "without using savings or credit.")
        if surplus > 0 and amount > surplus:
            months = math.ceil(amount / surplus)
            parts.append(f"Saving your average surplus of {m(surplus)}/month, you could set aside the full amount in about "
                         f"**{months} month{'s' if months != 1 else ''}**. A savings goal can track this.")
        if pos["savings"] > 0:
            parts.append(f"(Your savings accounts hold {m(pos['savings'])}, which I've left out of this check.)")
        content = " ".join(parts[:1]) + "\n\n" + " ".join(parts[1:])
        return Reply(content, "afford", "personal",
                     [card("Checking & cash", spendable), card("Due in 30 days", bills),
                      card("Left after purchase", left, tone)],
                     ["Accounts", "Payment reminders", "Transactions (3-month cash-flow average)"],
                     ["What payments are coming up?", "How can I save more money?"], DISCLAIMER_EST)

    def no_data(self, intent: str, what: str, where: str) -> Reply:
        return Reply(f"I don't have enough information to answer that yet — I couldn't find any {what} in your account. "
                     f"You can add them on the **{where}** page, and I'll use them right away.",
                     intent, "personal", suggestions=DEFAULT_SUGGESTIONS[:3])

    # ---- education
    def education(self, topic_key: str) -> Reply:
        topic = TOPICS[topic_key]
        content = topic["text"]
        kind = "educational"
        cards = []
        sources = ["FinPilot financial education library"]
        addendum = self.personal_addendum(topic_key)
        if addendum:
            content += "\n\n**For you:** " + addendum["text"]
            cards = addendum.get("cards", [])
            sources += addendum.get("sources", [])
            kind = "mixed"
        follow = {
            "credit_utilization": ["What's my credit utilization?", "What is a credit score?"],
            "snowball": ["Explain the debt avalanche method", "When will I be debt-free?"],
            "avalanche": ["How does the debt snowball method work?", "When will I be debt-free?"],
            "emergency_fund": ["How much money do I have across my accounts?", "How are my savings goals doing?"],
            "good_bad_debt": ["How much debt do I currently have?", "Explain the debt avalanche method"],
        }.get(topic_key, ["How can I save more money?", "What is my financial health?"])
        return Reply(content, f"education:{topic_key}", kind, cards, sources, follow, DISCLAIMER_EDU)

    def personal_addendum(self, topic_key: str) -> dict | None:
        uid = self.user.id
        if topic_key == "credit_utilization":
            pos = analytics.balance_totals(self.db, uid)
            if pos["card_limit"] > 0:
                u = pct(pos["card_debt"], pos["card_limit"])
                return {"text": f"Your current utilization is **{u:.1f}%** ({m(pos['card_debt'])} used of {m(pos['card_limit'])} in total limits).",
                        "cards": [card("Your utilization", f"{u:.1f}%", "neutral", money=False)], "sources": ["Credit cards"]}
        if topic_key in ("snowball", "avalanche"):
            plan = debt_svc.repayment_plan(self.db, self.user, ZERO, self.today)
            if plan["debts"]:
                debts = plan["debts"]
                target = (min(debts, key=lambda d: d["balance"]) if topic_key == "snowball"
                          else max(debts, key=lambda d: d["apr"]))
                why = "smallest balance" if topic_key == "snowball" else "highest interest rate"
                return {"text": f"With this method you'd focus extra payments on **{target['name']}** first (the {why}: "
                                f"{m(target['balance'])} at {target['apr']:.2f}% APR). The Debt page compares both plans for your exact balances.",
                        "sources": ["Loans", "Credit cards"]}
        if topic_key == "emergency_fund":
            pos = analytics.balance_totals(self.db, uid)
            avg = analytics.average_monthly_cashflow(self.db, uid, self.today)
            if avg["expenses"] > 0:
                months = pos["savings"] / avg["expenses"]
                return {"text": f"Your savings accounts hold {m(pos['savings'])}, about **{months:.1f} months** of your average expenses ({m(avg['expenses'])}/month).",
                        "sources": ["Bank accounts", "Transactions (last 3 complete months)"]}
        if topic_key in ("savings_rate", "dti"):
            h = health.health_overview(self.db, self.user, self.today)
            metric = next(mt for mt in h["metrics"] if mt["key"] == ("savings_rate" if topic_key == "savings_rate" else "debt_to_income"))
            if metric["value"] is not None:
                return {"text": f"Yours is **{metric['display']}** — {metric['detail']}", "sources": ["Transactions", "Loans", "Credit cards"]}
        if topic_key == "net_worth":
            pos = analytics.balance_totals(self.db, uid)
            return {"text": f"Based on your records your net worth is **{m(pos['net_worth'])}**.", "sources": ["Bank accounts", "Credit cards", "Loans"]}
        return None

    # ---- spending
    def h_spending(self, text: str) -> Reply:
        cats = find_categories(text, [c for c in self.categories if c.type == "expense"])
        tr = parse_period(text, self.today)
        if cats:
            return self.category_spend(cats, tr)
        flow = analytics.cashflow(self.db, self.user.id, tr.start, tr.end)
        if flow["expenses"] == 0:
            if not self.has_transactions():
                return self.no_data("spending", "transactions", "Transactions")
            return Reply(f"I don't see any expenses recorded {tr.label} ({self.range_text(tr)}).", "spending",
                         sources=["Transactions"], suggestions=["How much did I spend last month?", "What is my total income?"])
        breakdown = analytics.category_breakdown(self.db, self.user.id, tr.start, tr.end)
        top = breakdown[:3]
        parts = [f"{c['name']} ({m(c['amount'])})" for c in top]
        content = f"You spent **{m(flow['expenses'])}** {tr.label} ({self.range_text(tr)})."
        if parts:
            content += " Your largest categories were " + (", ".join(parts[:-1]) + f" and {parts[-1]}" if len(parts) > 1 else parts[0]) + "."
        comparison = self._compare_to_previous(tr, flow["expenses"])
        if comparison:
            content += " " + comparison
        cards = [card("Spent", flow["expenses"], "negative"), card("Income", flow["income"], "positive"),
                 card("Net", flow["net"], "positive" if flow["net"] >= 0 else "negative")]
        return Reply(content, "spending", "personal", cards, ["Transactions (bank accounts and credit cards)"],
                     ["Where am I spending the most?", "Which expense category increased the most?", "Am I following my monthly budget?"])

    def _compare_to_previous(self, tr: TimeRange, current: Decimal) -> str | None:
        if tr.kind != "month":
            return None
        prev = add_months(tr.start, -1)
        ps, pe = month_bounds(prev.year, prev.month)
        is_current_month = tr.start <= self.today <= tr.end
        if is_current_month:
            pe = date(prev.year, prev.month, min(self.today.day, pe.day))
        before = analytics.cashflow(self.db, self.user.id, ps, pe)["expenses"]
        if before == 0:
            return None
        diff = current - before
        when = f"by the same point in {calendar.month_name[prev.month]}" if is_current_month else f"in {calendar.month_name[prev.month]}"
        if abs(diff) < 1:
            return f"That's about the same as {when}."
        return f"That's **{m(abs(diff))} {'more' if diff > 0 else 'less'}** than {when} ({m(before)})."

    def category_spend(self, cats: list[TransactionCategory], tr: TimeRange) -> Reply:
        spent = analytics.spend_by_category(self.db, self.user.id, tr.start, tr.end)
        total = sum((spent.get(c.id, ZERO) for c in cats), ZERO)
        names = " and ".join(c.name for c in cats)
        all_exp = analytics.cashflow(self.db, self.user.id, tr.start, tr.end)["expenses"]
        content = f"You spent **{m(total)}** on {names} {tr.label} ({self.range_text(tr)})"
        content += f", which is {pct(total, all_exp):.0f}% of your total spending." if all_exp > 0 else "."
        if len(cats) > 1:
            content += " Breakdown: " + ", ".join(f"{c.name} {m(spent.get(c.id, ZERO))}" for c in cats) + "."
        cards = [card(names if len(cats) == 1 else "Combined", total, "negative")]
        if len(cats) == 1 and tr.kind == "month":
            b = budgets.get_budget(self.db, self.user.id, tr.start.year, tr.start.month)
            item = next((i for i in b.items if i.category_id == cats[0].id), None) if b else None
            if item:
                remaining = item.limit_amount - total
                content += (f" Your budget for {cats[0].name} is {m(item.limit_amount)}, so you have **{m(remaining)} left**."
                            if remaining >= 0 else f" That's **{m(-remaining)} over** your {m(item.limit_amount)} budget.")
                cards.append(card("Budget", item.limit_amount))
                cards.append(card("Remaining", remaining, "positive" if remaining >= 0 else "negative"))
        return Reply(content, "category_spending", "personal", cards, ["Transactions", "Budgets"],
                     ["Where am I spending the most?", "How can I save more money?", "Am I following my monthly budget?"])

    def h_top_categories(self, text: str) -> Reply:
        tr = parse_period(text, self.today)
        breakdown = analytics.category_breakdown(self.db, self.user.id, tr.start, tr.end)
        if not breakdown:
            if not self.has_transactions():
                return self.no_data("top_categories", "transactions", "Transactions")
            return Reply(f"I don't see any expenses recorded {tr.label}.", "top_categories", sources=["Transactions"])
        total = sum(c["amount"] for c in breakdown)
        lines = [f"- **{c['name']}** — {m(c['amount'])} ({c['percent']:.0f}%)" for c in breakdown[:5]]
        content = f"Here's where your money went {tr.label} ({self.range_text(tr)}), out of {m(total)} in total spending:\n" + "\n".join(lines)
        top = breakdown[0]
        content += f"\n\n{top['name']} is your largest category."
        disc = [c for c in breakdown if c["name"] in {"Dining", "Shopping", "Entertainment", "Subscriptions", "Travel"}]
        if disc:
            content += f" Among flexible (discretionary) categories, {disc[0]['name']} is the biggest at {m(disc[0]['amount'])}."
        return Reply(content, "top_categories", "personal",
                     [card(c["name"], c["amount"], "neutral") for c in breakdown[:3]], ["Transactions"],
                     ["How can I save more money?", "Which expense category increased the most?", "Am I following my monthly budget?"])

    def h_category_change(self, text: str) -> Reply:
        tr = parse_period(text, self.today)
        if tr.kind != "month":
            tr = parse_period("this month", self.today)
        cur_start = tr.start
        is_current = tr.start <= self.today <= tr.end
        cur_end = self.today if is_current else tr.end
        prev = add_months(cur_start, -1)
        ps, pe = month_bounds(prev.year, prev.month)
        if is_current:
            pe = date(prev.year, prev.month, min(self.today.day, pe.day))
        cur = analytics.spend_by_category(self.db, self.user.id, cur_start, cur_end)
        before = analytics.spend_by_category(self.db, self.user.id, ps, pe)
        if not cur and not before:
            return self.no_data("category_change", "expenses for these months", "Transactions")
        names = {c.id: c.name for c in self.categories}
        changes = sorted(
            [(names.get(cid, "Uncategorized"), cur.get(cid, ZERO), before.get(cid, ZERO))
             for cid in set(cur) | set(before)],
            key=lambda x: x[1] - x[2], reverse=True)
        up = [c for c in changes if c[1] - c[2] > 0]
        down = [c for c in reversed(changes) if c[1] - c[2] < 0]
        basis = (f"comparing {calendar.month_name[cur_start.month]} 1–{self.today.day} with the same days of {calendar.month_name[prev.month]}"
                 if is_current else f"comparing {calendar.month_name[cur_start.month]} with {calendar.month_name[prev.month]}")
        if not up:
            content = f"Good news — no expense category increased ({basis})."
        else:
            name, c_amt, b_amt = up[0]
            rel = f" (+{pct(c_amt - b_amt, b_amt):.0f}%)" if b_amt > 0 else ""
            content = f"**{name}** increased the most: {m(b_amt)} → {m(c_amt)}, up {m(c_amt - b_amt)}{rel} ({basis})."
            if len(up) > 1:
                content += "\n\nOther increases:\n" + "\n".join(f"- {n}: +{m(c - b)}" for n, c, b in up[1:4])
        if down:
            n, c, b = down[0]
            content += f"\n\nThe biggest decrease was **{n}**, down {m(b - c)}."
        return Reply(content, "category_change", "personal", [], ["Transactions"],
                     ["Where am I spending the most?", "How can I save more money?"])

    # ---- income & savings
    def h_income(self, text: str) -> Reply:
        tr = parse_period(text, self.today)
        flow = analytics.cashflow(self.db, self.user.id, tr.start, tr.end)
        if flow["income"] == 0:
            if not self.has_transactions():
                return self.no_data("income", "transactions", "Transactions")
            return Reply(f"I don't see any income recorded {tr.label} ({self.range_text(tr)}).", "income", sources=["Transactions"],
                         suggestions=["What is my total income this year?", "How much did I spend this month?"])
        sources = analytics.category_breakdown(self.db, self.user.id, tr.start, tr.end, "income")
        content = f"Your total income {tr.label} was **{m(flow['income'])}** ({self.range_text(tr)})."
        if sources:
            content += " Sources: " + ", ".join(f"{s['name']} {m(s['amount'])}" for s in sources[:4]) + "."
        content += f" After {m(flow['expenses'])} of expenses, your net cash flow is **{m(flow['net'])}**."
        return Reply(content, "income", "personal",
                     [card("Income", flow["income"], "positive"), card("Expenses", flow["expenses"], "negative"),
                      card("Net", flow["net"], "positive" if flow["net"] >= 0 else "negative")],
                     ["Transactions"], ["How much did I save?", "How much did I spend this month?"])

    def h_savings(self, text: str) -> Reply:
        tr = parse_period(text, self.today)
        flow = analytics.cashflow(self.db, self.user.id, tr.start, tr.end)
        if flow["income"] == 0 and flow["expenses"] == 0:
            return self.no_data("savings", "income or expenses for that period", "Transactions")
        rate = pct(flow["net"], flow["income"]) if flow["income"] > 0 else None
        content = (f"{tr.label[0].upper() + tr.label[1:]} you earned {m(flow['income'])} and spent {m(flow['expenses'])}, "
                   f"so you saved **{m(flow['net'])}**" if flow["net"] >= 0 else
                   f"{tr.label[0].upper() + tr.label[1:]} you spent {m(-flow['net'])} more than you earned ({m(flow['expenses'])} vs {m(flow['income'])})")
        content += f" — a savings rate of **{rate:.1f}%**." if rate is not None and flow["net"] >= 0 else "."
        if tr.kind == "month" and tr.start <= self.today <= tr.end:
            content += " (The month isn't over yet, so this can still change.)"
        avg = analytics.average_monthly_cashflow(self.db, self.user.id, self.today)
        if avg["months"]:
            content += f"\n\nOver the last {int(avg['months'])} complete months you saved {m(avg['net'])}/month on average."
        return Reply(content, "savings", "personal",
                     [card("Saved", flow["net"], "positive" if flow["net"] >= 0 else "negative"),
                      card("Savings rate", f"{rate:.1f}%" if rate is not None else "—", money=False)],
                     ["Transactions"], ["How can I save more money?", "What is a good savings rate?"])

    def h_save_more(self, text: str) -> Reply:
        sugg = budgets.savings_suggestions(self.db, self.user, self.today)
        avg = analytics.average_monthly_cashflow(self.db, self.user.id, self.today)
        if not sugg and avg["months"] == 0:
            return self.no_data("save_more", "spending history", "Transactions")
        lines = []
        total_month = ZERO
        for s in sugg[:3]:
            total_month += Decimal(str(s["monthly_savings"]))
            lines.append(f"- **{s['category']}**: you average {m(s['average_monthly'])}/month. Cutting {m(s['suggested_reduction'])} would save ~{m(s['annual_savings'])} a year.")
        content = "Based on your spending over the last 3 complete months, here's where you could save:\n" + "\n".join(lines) if lines else \
            "Your discretionary spending is already modest, so there's no obvious category to trim."
        if total_month > 0:
            content += f"\n\nTogether that's about **{m(total_month)} more per month** ({m(total_month * 12)} per year)."
        b = budgets.get_budget(self.db, self.user.id, self.today.year, self.today.month)
        if b:
            st = budgets.budget_status(self.db, self.user, b, self.today)
            over = [i for i in st["items"] if i["status"] == "exceeded"]
            if over:
                content += "\n\nThis month you're already over budget in " + ", ".join(i["category"] for i in over) + " — a good place to start."
        subs = next((c for c in self.categories if c.name == "Subscriptions"), None)
        if subs:
            s3 = analytics.spend_by_category(self.db, self.user.id, add_months(date(self.today.year, self.today.month, 1), -3),
                                             date(self.today.year, self.today.month, 1) - timedelta(days=1)).get(subs.id, ZERO)
            if s3 > 0:
                content += f"\n\nTip: review your subscriptions (about {m(s3 / 3)}/month) and cancel any you rarely use."
        return Reply(content, "save_more", "personal",
                     [card("Potential monthly savings", total_month, "positive")] if total_month else [],
                     ["Transactions (last 3 complete months)", "Budgets"],
                     ["Where am I spending the most?", "Am I following my monthly budget?", "How are my savings goals doing?"],
                     DISCLAIMER_EST)

    # ---- budgets
    def h_budget(self, text: str) -> Reply:
        tr = parse_period(text, self.today)
        y, mo = (tr.start.year, tr.start.month) if tr.kind == "month" else (self.today.year, self.today.month)
        b = budgets.get_budget(self.db, self.user.id, y, mo)
        if not b or not b.items:
            return Reply(f"You don't have a budget set up for {calendar.month_name[mo]} {y} yet. Create one on the **Budgets** "
                         "page — set a limit per category and I'll track it against your spending automatically.",
                         "budget", "personal", suggestions=["Explain the 50/30/20 rule", "Where am I spending the most?"])
        st = budgets.budget_status(self.db, self.user, b, self.today)
        t = st["totals"]
        content = (f"For {st['label']} you've spent **{m(t['spent'])} of your {m(t['limit'])} budget** ({t['percent_used']:.0f}% used), "
                   f"with {m(t['remaining'])} remaining.")
        if st["month_progress_percent"] < 100:
            content += f" ({st['month_progress_percent']:.0f}% of the month has passed.)"
        over = [i for i in st["items"] if i["status"] == "exceeded"]
        warn = [i for i in st["items"] if i["status"] == "warning"]
        if over:
            content += "\n\n**Over budget:**\n" + "\n".join(f"- {i['category']}: {m(i['spent'])} of {m(i['limit'])} ({m(-i['remaining'])} over)" for i in over)
        if warn:
            content += "\n\n**Close to the limit:**\n" + "\n".join(f"- {i['category']}: {m(i['remaining'])} left ({i['percent_used']:.0f}% used)" for i in warn)
        if not over and not warn:
            content += "\n\nEvery category is within a healthy range — you're following your budget well."
        else:
            ok = st["counts"]["healthy"]
            content += f"\n\n{ok} of {len(st['items'])} categories are on track."
        return Reply(content, "budget", "personal",
                     [card("Spent", t["spent"], "negative"), card("Budget", t["limit"]),
                      card("Remaining", t["remaining"], "positive" if t["remaining"] >= 0 else "negative")],
                     ["Budgets", "Transactions"], ["How can I save more money?", "Where am I spending the most?"])

    # ---- accounts
    def h_balances(self, text: str) -> Reply:
        accounts = list(self.db.scalars(select(BankAccount).where(BankAccount.user_id == self.user.id).order_by(BankAccount.account_type)))
        if not accounts:
            return self.no_data("balances", "bank accounts", "Accounts")
        pos = analytics.balance_totals(self.db, self.user.id)
        lines = [f"- {a.name} ({a.institution}, {a.account_type}): {m(a.current_balance)}" for a in accounts]
        content = f"You have **{m(pos['cash'])}** across {len(accounts)} account{'s' if len(accounts) != 1 else ''}:\n" + "\n".join(lines)
        content += f"\n\nThat's {m(pos['checking'])} in checking and {m(pos['savings'])} in savings."
        pending = sum((a.current_balance - a.available_balance for a in accounts), ZERO)
        if pending > 0:
            content += f" {m(pending)} is held by pending transactions."
        return Reply(content, "balances", "personal",
                     [card("Total", pos["cash"], "positive"), card("Checking", pos["checking"]), card("Savings", pos["savings"])],
                     ["Bank accounts"], ["What is my net worth?", "How much debt do I currently have?"])

    def h_net_worth(self, text: str) -> Reply:
        pos = analytics.balance_totals(self.db, self.user.id)
        if pos["account_count"] == 0 and pos["card_count"] == 0 and pos["loan_count"] == 0:
            return self.no_data("net_worth", "accounts, cards or loans", "Accounts")
        content = (f"Your net worth is **{m(pos['net_worth'])}**: {m(pos['cash'])} in bank accounts minus "
                   f"{m(pos['card_debt'])} of credit card balances and {m(pos['loan_debt'])} in loans.\n\n"
                   "FinPilot doesn't track property, vehicles or investments, so this reflects cash and debts only.")
        return Reply(content, "net_worth", "personal",
                     [card("Assets", pos["cash"], "positive"), card("Debts", pos["total_debt"], "negative"),
                      card("Net worth", pos["net_worth"], "positive" if pos["net_worth"] >= 0 else "negative")],
                     ["Bank accounts", "Credit cards", "Loans"], ["How much debt do I currently have?", "What is my financial health?"])

    # ---- debt & credit
    def h_debt(self, text: str) -> Reply:
        loans = list(self.db.scalars(select(Loan).where(Loan.user_id == self.user.id)))
        cards_ = list(self.db.scalars(select(CreditCard).where(CreditCard.user_id == self.user.id)))
        if not loans and not cards_:
            return self.no_data("debt", "loans or credit cards", "Debt")
        pos = analytics.balance_totals(self.db, self.user.id)
        lines = []
        for l in loans:
            s = debt_svc.loan_summary(self.db, l, self.today)
            payoff = date.fromisoformat(s["estimated_payoff_date"]).strftime("%b %Y") if s["estimated_payoff_date"] else "n/a"
            lines.append(f"- **{l.name}**: {m(l.current_balance)} at {l.interest_rate:.2f}% APR, {m(l.monthly_payment)}/month (est. payoff {payoff})")
        for c in cards_:
            if c.current_balance > 0:
                lines.append(f"- **{c.name}** (credit card): {m(c.current_balance)} at {c.apr:.2f}% APR")
        content = (f"You currently owe **{m(pos['total_debt'])}** in total — {m(pos['loan_debt'])} in loans and "
                   f"{m(pos['card_debt'])} on credit cards.\n" + "\n".join(lines))
        content += f"\n\nYour required loan payments add up to {m(pos['loan_monthly_payments'])} per month."
        return Reply(content, "debt", "personal",
                     [card("Total debt", pos["total_debt"], "negative"), card("Loans", pos["loan_debt"]),
                      card("Credit cards", pos["card_debt"]), card("Monthly loan payments", pos["loan_monthly_payments"])],
                     ["Loans", "Credit cards"], ["When will I be debt-free?", "How does the debt snowball method work?"])

    def h_debt_plan(self, text: str) -> Reply:
        extra = parse_amount(text) or ZERO
        plan = debt_svc.repayment_plan(self.db, self.user, extra, self.today)
        if not plan["debts"]:
            return self.no_data("debt_plan", "outstanding debts", "Debt")
        sb, av, mn = plan["plans"]["snowball"], plan["plans"]["avalanche"], plan["plans"]["minimum"]

        def when(p):
            return date.fromisoformat(p["debt_free_date"]).strftime("%B %Y") if p["debt_free_date"] else "not within 50 years"

        extra_txt = f" plus an extra {m(extra)}/month" if extra > 0 else ""
        best = plan["recommendation"]
        first = plan["plans"][best]["payoff_order"][0]["name"] if plan["plans"][best]["payoff_order"] else None
        if av["total_interest"] == sb["total_interest"]:
            content = (f"Paying your current amounts{extra_txt} and rolling each paid-off debt's payment into the next, "
                       f"you'd be debt-free around **{when(av)}**, paying about {m(av['total_interest'])} in total interest.")
            content += ("\n\nFor your debts the snowball and avalanche methods target them in the same order"
                        + (f" (starting with **{first}**)" if first else "") + ", so both give the same result.")
        else:
            content = (f"Paying your current amounts{extra_txt}, you'd be debt-free around **{when(av)}** using the avalanche method "
                       f"({m(av['total_interest'])} total interest) or **{when(sb)}** using the snowball method ({m(sb['total_interest'])} interest).")
            content += (f"\n\nThe **{best}** method costs the least interest for your debts"
                        + (f", starting with **{first}**." if first else "."))
        if extra == 0:
            content += f"\n\nWith minimum payments only and no rollover it would take until {when(mn)} ({m(mn['total_interest'])} interest)."
            content += " Try asking \"When will I be debt-free if I pay an extra $200?\" to see the effect of extra payments."
        elif mn["total_interest"] and av["total_interest"] is not None:
            saved = Decimal(str(mn["total_interest"])) - Decimal(str(av["total_interest"]))
            if saved > 0:
                content += f"\n\nCompared with paying only the minimums, that saves about **{m(saved)}** in interest."
        return Reply(content, "debt_plan", "personal",
                     [card("Avalanche interest", av["total_interest"]), card("Snowball interest", sb["total_interest"])],
                     ["Loans", "Credit cards"],
                     ["Explain the debt avalanche method", "How does the debt snowball method work?", "How much debt do I currently have?"],
                     DISCLAIMER_EST)

    def h_credit(self, text: str) -> Reply:
        cards_ = list(self.db.scalars(select(CreditCard).where(CreditCard.user_id == self.user.id)))
        if "credit score" in text:
            pos = analytics.balance_totals(self.db, self.user.id)
            util = pct(pos["card_debt"], pos["card_limit"]) if pos["card_limit"] else 0
            loans_exist = self.db.scalar(select(Loan.id).where(Loan.user_id == self.user.id).limit(1)) is not None
            sc = credit_svc.simulated_credit_score(self.db, self.user.id, cards_, util, bool(cards_) and loans_exist)
            if not sc["available"]:
                return Reply(sc["message"], "credit_score", "personal")
            return Reply(f"Your **simulated** demo score is **{sc['score']}** ({sc['band']}). {sc['disclaimer']}\n\n"
                         + "\n".join(f"- {f['name']}: {'+' if f['impact'] >= 0 else ''}{f['impact']} — {f['detail']}" for f in sc["factors"]),
                         "credit_score", "mixed", sources=["Credit cards", "Credit payments"],
                         suggestions=["What is a credit score?", "Explain credit utilization"])
        if not cards_:
            return self.no_data("credit", "credit cards", "Credit")
        pos = analytics.balance_totals(self.db, self.user.id)
        util = pct(pos["card_debt"], pos["card_limit"])
        rating, note = credit_svc.utilization_rating(util)
        lines = []
        for c in cards_:
            s = credit_svc.card_summary(self.db, c, self.today)
            lines.append(f"- **{c.name}**: {m(s['current_balance'])} of {m(s['credit_limit'])} ({s['utilization']:.0f}%), "
                         f"{m(s['available_credit'])} available, next due {_short(s['next_due_date'])}")
        content = (f"Your overall credit utilization is **{util:.1f}%** — {m(pos['card_debt'])} used of {m(pos['card_limit'])}, "
                   f"leaving **{m(pos['card_limit'] - pos['card_debt'])} available**.\n" + "\n".join(lines) + f"\n\n{note}")
        return Reply(content, "credit", "personal",
                     [card("Utilization", f"{util:.1f}%", money=False), card("Balance", pos["card_debt"], "negative"),
                      card("Available", pos["card_limit"] - pos["card_debt"], "positive")],
                     ["Credit cards"], ["Explain credit utilization", "What payments are coming up?", "What is my simulated credit score?"])

    # ---- payments
    def h_upcoming(self, text: str) -> Reply:
        items = [i for i in upcoming_payments(self.db, self.user.id, self.today, days=30) if i["status"] != "paid"]
        if not items:
            return Reply("You have no unpaid bills, card payments or loan payments due in the next 30 days.", "upcoming",
                         "personal", sources=["Payment reminders", "Credit cards", "Loans"],
                         suggestions=["How much did I spend this month?", "Am I following my monthly budget?"])
        total = sum((Decimal(str(i["amount"])) for i in items if i["amount"] is not None), ZERO)
        lines = []
        for i in items[:8]:
            d = date.fromisoformat(i["due_date"])
            when = "today" if i["days_until"] == 0 else ("overdue" if i["days_until"] < 0 else f"in {i['days_until']} days")
            amt = m(i["amount"]) if i["amount"] is not None else "amount varies"
            lines.append(f"- **{i['title']}** — {amt}, due {_short(i['due_date'])} ({when})")
        content = f"You have **{len(items)} payment{'s' if len(items) != 1 else ''}** coming up in the next 30 days, totaling about **{m(total)}**:\n" + "\n".join(lines)
        checking = analytics.balance_totals(self.db, self.user.id)["checking"]
        if checking > 0:
            content += (f"\n\nYour checking balance is {m(checking)}, which "
                        + ("covers these payments." if checking >= total else f"is {m(total - checking)} short of covering them — keep an eye on incoming income."))
        return Reply(content, "upcoming", "personal", [card("Due in 30 days", total, "negative")],
                     ["Payment reminders", "Credit cards", "Loans"], ["How much money do I have across my accounts?", "How much debt do I currently have?"])

    # ---- goals
    def h_goal_calc(self, text: str) -> Reply:
        amount = parse_amount(text)
        months = parse_duration_months(text)
        goals = self.goals()
        goal = find_goal(text, goals) if goals else None
        if (amount is None or months is None) and goal:
            return self.goal_detail(goal)
        if amount is None or months is None:
            return Reply("I can work that out — tell me the amount and the time frame, for example: "
                         "\"I want to save $10,000 in one year. How much should I save every month?\"",
                         "goal_calc", "general", suggestions=["How are my savings goals doing?", "I want to save $10,000 in one year"])
        monthly = (amount / months).quantize(Decimal("0.01"), rounding=ROUND_CEILING)
        rounded = Decimal(math.ceil(monthly))
        exact = f" ({m(monthly)} exactly)" if rounded != monthly else ""
        content = (f"To save **{m(amount)}** in {months} month{'s' if months != 1 else ''}, you'd need to set aside about "
                   f"**${rounded:,.0f} per month**{exact}, assuming no interest or investment returns.")
        avg = analytics.average_monthly_cashflow(self.db, self.user.id, self.today)
        if avg["months"]:
            surplus = avg["net"]
            if surplus >= monthly:
                content += f"\n\nYou've averaged a {m(surplus)}/month surplus recently, so this looks achievable from your current cash flow."
            elif surplus > 0:
                needed = math.ceil(amount / surplus)
                content += (f"\n\nYour recent average surplus is {m(surplus)}/month, which is {m(monthly - surplus)} short. "
                            f"At {m(surplus)}/month it would take about {needed} months — or you could trim spending to close the gap.")
            else:
                content += "\n\nRecently your expenses have matched or exceeded income, so you'd need to free up money in your budget first."
        content += "\n\nYou can save this as a goal on the **Financial Goals** page to track progress."
        return Reply(content, "goal_calc", "personal" if avg["months"] else "general",
                     [card("Monthly savings needed", monthly, "neutral")], ["Your question", "Transactions (cash-flow average)"],
                     ["How are my savings goals doing?", "How can I save more money?"], DISCLAIMER_EST)

    def goal_detail(self, goal: FinancialGoal) -> Reply:
        s = goals_svc.goal_summary(self.db, goal, self.today)
        target = date.fromisoformat(s["target_date"]).strftime("%B %Y")
        content = (f"**{goal.name}**: you've saved {m(s['current_amount'])} of {m(s['target_amount'])} "
                   f"({s['progress_percent']:.0f}%). {m(s['remaining_amount'])} to go.")
        if s["status"] == "completed":
            content += " You've reached this goal — congratulations!"
        else:
            content += (f"\n\nTo reach it by {target} ({s['months_remaining']} months), you need to save about "
                        f"**{m(s['required_monthly'])} per month**.")
            if s["monthly_contribution"] > 0:
                if s["status"] == "on_track":
                    content += f" Your plan of {m(s['monthly_contribution'])}/month keeps you on track."
                else:
                    est = date.fromisoformat(s["estimated_completion_date"]).strftime("%B %Y") if s["estimated_completion_date"] else "later"
                    content += (f" Your current plan is {m(s['monthly_contribution'])}/month, which is {m(s['monthly_gap'])} short — "
                                f"at that pace you'd finish around {est}. You could raise the contribution or extend the deadline.")
        return Reply(content, "goal_detail", "personal",
                     [card("Saved", s["current_amount"], "positive"), card("Remaining", s["remaining_amount"]),
                      card("Needed / month", s["required_monthly"])],
                     ["Financial goals"], ["How are my savings goals doing?", "How can I save more money?"], DISCLAIMER_EST)

    def h_goal_status(self, text: str) -> Reply:
        goals = self.goals()
        if not goals:
            return Reply("You haven't created any savings goals yet. Add one on the **Financial Goals** page — for example an "
                         "emergency fund or a vacation — and I'll track your progress.", "goal_status", "personal",
                         suggestions=["Explain an emergency fund", "I want to save $10,000 in one year"])
        goal = find_goal(text, goals)
        if goal and len(goals) > 1:
            return self.goal_detail(goal)
        rows = [goals_svc.goal_summary(self.db, g, self.today) for g in goals]
        label = {"on_track": "on track", "behind": "behind", "completed": "completed", "no_plan": "no monthly plan"}
        lines = [f"- **{r['name']}**: {m(r['current_amount'])} of {m(r['target_amount'])} ({r['progress_percent']:.0f}%) — "
                 f"{label[r['status']]}, needs {m(r['required_monthly'])}/month" for r in rows]
        aff = goals_svc.affordability(self.db, self.user.id, goals, self.today)
        content = f"You have {len(goals)} savings goal{'s' if len(goals) != 1 else ''}:\n" + "\n".join(lines) + f"\n\n{aff['message']}"
        total_saved = sum(Decimal(str(r["current_amount"])) for r in rows)
        total_target = sum(Decimal(str(r["target_amount"])) for r in rows)
        return Reply(content, "goal_status", "personal",
                     [card("Total saved", total_saved, "positive"), card("Total target", total_target),
                      card("Needed / month", aff["required_monthly_total"])],
                     ["Financial goals", "Transactions (cash-flow average)"],
                     [f"How much do I need to save each month for {rows[0]['name'].lower()}?", "How can I save more money?"])

    # ---- overview
    def h_health(self, text: str) -> Reply:
        h = health.health_overview(self.db, self.user, self.today)
        if h["score"] is None:
            return self.no_data("health", "complete months of income and expenses", "Transactions")
        content = f"Your illustrative FinPilot health score is **{h['score']}/100 ({h['band']})**.\n\n"
        content += "\n".join(f"- **{mt['label']}**: {mt['display']}" for mt in h["metrics"] if mt["status"] != "unknown")
        if h["tips"]:
            content += "\n\n**Suggestions:**\n" + "\n".join(f"- {t}" for t in h["tips"][:3])
        return Reply(content, "health", "personal", [card("Health score", f"{h['score']}/100", money=False)],
                     ["Accounts", "Transactions", "Loans", "Credit cards", "Budgets", "Goals"],
                     ["How can I save more money?", "When will I be debt-free?"], h["disclaimer"])

    def h_transactions(self, text: str) -> Reply:
        tr = parse_period(text, self.today)
        if re.search(r"recent|last (few )?(transactions|purchases)", text):
            rows = list(self.db.scalars(select(Transaction).where(Transaction.user_id == self.user.id)
                                        .order_by(Transaction.date.desc(), Transaction.id.desc()).limit(6)))
            title = "Your most recent transactions"
        else:
            rows = list(self.db.scalars(select(Transaction).where(
                Transaction.user_id == self.user.id, Transaction.type == "expense",
                Transaction.date >= tr.start, Transaction.date <= tr.end).order_by(Transaction.amount.desc()).limit(5)))
            title = f"Your largest expenses {tr.label}"
        if not rows:
            return self.no_data("transactions", "matching transactions", "Transactions")
        sign = {"income": "+", "transfer_in": "+"}
        lines = [f"- {_short(t.date.isoformat())} · **{t.description}** · {sign.get(t.type, '−')}{m(t.amount)}"
                 + (f" · {t.category.name}" if t.category else "") for t in rows]
        return Reply(f"{title}:\n" + "\n".join(lines), "transactions", "personal", [], ["Transactions"],
                     ["Where am I spending the most?", "How much did I spend this month?"])


def answer_question(db: Session, user: User, message: str, today: date | None = None) -> dict:
    return FinancialAssistant(db, user, today).answer(message).as_dict()
