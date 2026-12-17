from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import TransactionCategory

# name, type, icon (lucide name), color, discretionary
DEFAULT_CATEGORIES: list[tuple[str, str, str, str, bool]] = [
    ("Salary", "income", "briefcase", "#008a17", False),
    ("Freelance", "income", "laptop", "#00b894", False),
    ("Business Income", "income", "store", "#257de0", False),
    ("Other Income", "income", "plus-circle", "#6a4ce2", False),
    ("Housing", "expense", "home", "#257de0", False),
    ("Groceries", "expense", "shopping-basket", "#f47230", False),
    ("Transportation", "expense", "car", "#00b894", False),
    ("Shopping", "expense", "shopping-bag", "#f2a600", True),
    ("Entertainment", "expense", "film", "#ee7fac", True),
    ("Healthcare", "expense", "heart-pulse", "#008a17", False),
    ("Utilities", "expense", "zap", "#6a4ce2", False),
    ("Education", "expense", "graduation-cap", "#ec4647", False),
    ("Subscriptions", "expense", "repeat", "#1b64be", True),
    ("Dining", "expense", "utensils", "#c2410c", True),
    ("Travel", "expense", "plane", "#0e7490", True),
    ("Debt Payments", "expense", "landmark", "#64748b", False),
    ("Other", "expense", "circle-ellipsis", "#8a8f98", False),
]


def ensure_default_categories(db: Session) -> None:
    existing = {
        (c.name, c.type)
        for c in db.scalars(select(TransactionCategory).where(TransactionCategory.user_id.is_(None)))
    }
    for name, typ, icon, color, discretionary in DEFAULT_CATEGORIES:
        if (name, typ) not in existing:
            db.add(
                TransactionCategory(
                    user_id=None, name=name, type=typ, icon=icon, color=color,
                    is_discretionary=discretionary, is_system=True,
                )
            )
    db.flush()


def visible_categories(db: Session, user_id: int) -> list[TransactionCategory]:
    return list(
        db.scalars(
            select(TransactionCategory)
            .where(or_(TransactionCategory.user_id.is_(None), TransactionCategory.user_id == user_id))
            .order_by(TransactionCategory.type, TransactionCategory.name)
        )
    )


def get_category_by_name(db: Session, name: str, typ: str = "expense") -> TransactionCategory | None:
    return db.scalar(
        select(TransactionCategory).where(
            TransactionCategory.user_id.is_(None),
            TransactionCategory.name == name,
            TransactionCategory.type == typ,
        )
    )


def get_usable_category(db: Session, category_id: int, user_id: int) -> TransactionCategory | None:
    cat = db.get(TransactionCategory, category_id)
    if cat is None or (cat.user_id is not None and cat.user_id != user_id):
        return None
    return cat
