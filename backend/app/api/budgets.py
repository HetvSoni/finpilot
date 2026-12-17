from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_owned
from app.database.session import get_db
from app.models import Budget, BudgetCategory, User
from app.schemas.common import Message
from app.schemas.finance import BudgetCopyRequest, BudgetCreate, BudgetUpdate
from app.services import analytics, budgets
from app.services.categories import get_usable_category
from app.utils.money import month_bounds

router = APIRouter(prefix="/api/budgets", tags=["Budgets"])


def _apply_items(db: Session, user: User, budget: Budget, items) -> None:
    budget.items.clear()
    db.flush()
    for it in items:
        cat = get_usable_category(db, it.category_id, user.id)
        if cat is None or cat.type != "expense":
            raise HTTPException(status_code=422, detail="Budgets can only include expense categories.")
        budget.items.append(BudgetCategory(category_id=cat.id, limit_amount=it.limit_amount))


@router.get("")
def list_budgets(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Budget).where(Budget.user_id == user.id).order_by(Budget.year.desc(), Budget.month.desc()))
    out = []
    for b in rows:
        s = budgets.budget_status(db, user, b)
        out.append({k: s[k] for k in ("id", "year", "month", "label", "name", "totals", "counts")})
    return out


@router.get("/month")
def budget_for_month(year: int = Query(..., ge=2000, le=2100), month: int = Query(..., ge=1, le=12),
                     user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Budget status for a month: limits, actual spending (computed live from
    transactions), remaining amounts and warning levels."""
    b = budgets.get_budget(db, user.id, year, month)
    start, end = month_bounds(year, month)
    result = {
        "budget": budgets.budget_status(db, user, b) if b else None,
        "history": budgets.budget_history(db, user, year, month),
        "spending_by_category": analytics.category_breakdown(db, user.id, start, end),
        "suggestions": budgets.savings_suggestions(db, user),
        "previous_exists": budgets.get_budget(db, user.id, *( (year, month - 1) if month > 1 else (year - 1, 12) )) is not None,
    }
    return result


@router.post("", status_code=201)
def create_budget(body: BudgetCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if budgets.get_budget(db, user.id, body.year, body.month):
        raise HTTPException(status_code=409, detail="A budget already exists for this month. Edit it instead.")
    b = Budget(user_id=user.id, year=body.year, month=body.month, name=body.name, notes=body.notes)
    db.add(b)
    _apply_items(db, user, b, body.items)
    db.commit()
    return budgets.budget_status(db, user, b)


@router.post("/copy", status_code=201)
def copy_budget(body: BudgetCopyRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    src = budgets.get_budget(db, user.id, body.from_year, body.from_month)
    if not src:
        raise HTTPException(status_code=404, detail="There is no budget in the source month to copy.")
    if budgets.get_budget(db, user.id, body.to_year, body.to_month):
        raise HTTPException(status_code=409, detail="A budget already exists for the target month.")
    b = Budget(user_id=user.id, year=body.to_year, month=body.to_month, name=src.name, notes=src.notes)
    db.add(b)
    for it in src.items:
        b.items.append(BudgetCategory(category_id=it.category_id, limit_amount=it.limit_amount))
    db.commit()
    return budgets.budget_status(db, user, b)


@router.patch("/{budget_id}")
def update_budget(budget_id: int, body: BudgetUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    b = get_owned(db, Budget, budget_id, user, "Budget")
    if body.name is not None:
        b.name = body.name
    if "notes" in body.model_fields_set:
        b.notes = body.notes
    if body.items is not None:
        _apply_items(db, user, b, body.items)
    db.commit()
    db.refresh(b)
    return budgets.budget_status(db, user, b)


@router.delete("/{budget_id}", response_model=Message)
def delete_budget(budget_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    b = get_owned(db, Budget, budget_id, user, "Budget")
    db.delete(b)
    db.commit()
    return Message(message="Budget deleted. Your transactions were not affected.")


@router.get("/suggestions")
def suggestions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return budgets.savings_suggestions(db, user, date.today())
