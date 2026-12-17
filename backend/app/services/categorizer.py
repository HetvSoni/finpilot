"""Keyword-based automatic categorization used for simulated bank imports and
for the "suggest category" helper in the transaction form."""
from __future__ import annotations

import re

RULES: list[tuple[str, str, tuple[str, ...]]] = [
    ("income", "Salary", ("payroll", "salary", "direct dep", "paycheck", "wages")),
    ("income", "Freelance", ("freelance", "upwork", "consulting", "contract work", "gig")),
    ("income", "Other Income", ("interest", "refund", "cashback", "dividend", "reimburse")),
    ("expense", "Housing", ("rent", "mortgage", "apartment", "landlord", "hoa", "property")),
    ("expense", "Groceries", ("grocery", "groceries", "market", "supermarket", "freshmart", "foods")),
    ("expense", "Transportation", ("gas", "fuel", "uber", "lyft", "ride", "transit", "metro card", "parking", "toll", "train", "bus")),
    ("expense", "Dining", ("restaurant", "cafe", "coffee", "pizza", "burger", "diner", "bistro", "takeout", "grill", "sushi")),
    ("expense", "Subscriptions", ("subscription", "streamflix", "netflix", "spotify", "tunify", "cloudbox", "membership", "prime")),
    ("expense", "Utilities", ("electric", "power", "water", "internet", "fibernet", "phone", "utility", "gas & electric")),
    ("expense", "Healthcare", ("pharmacy", "doctor", "clinic", "dental", "hospital", "medical", "health")),
    ("expense", "Entertainment", ("cinema", "movie", "concert", "game", "theater", "museum", "tickets")),
    ("expense", "Shopping", ("apparel", "store", "mall", "outlet", "electronics", "shop", "clothing")),
    ("expense", "Education", ("tuition", "course", "books", "school", "university", "udemy")),
    ("expense", "Travel", ("airline", "hotel", "airbnb", "flight", "travel", "resort")),
    ("expense", "Debt Payments", ("loan payment", "student loan", "auto loan")),
]


def suggest_category(description: str, typ: str | None = None) -> tuple[str, str] | None:
    """Return (type, category name) for the first matching rule."""
    text = description.lower()
    for rule_type, name, keywords in RULES:
        if typ and rule_type != typ:
            continue
        for kw in keywords:
            if re.search(r"\b" + re.escape(kw), text):
                return rule_type, name
    return None
