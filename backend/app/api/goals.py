from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_owned
from app.database.session import get_db
from app.models import FinancialGoal, GoalContribution, User
from app.schemas.common import Message
from app.schemas.finance import ContributionCreate, ContributionOut, GoalCreate, GoalUpdate
from app.services import goals as goals_svc
from app.utils.money import f2

router = APIRouter(prefix="/api/goals", tags=["Financial goals"])


@router.get("")
def list_goals(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    goals = list(db.scalars(select(FinancialGoal).where(FinancialGoal.user_id == user.id).order_by(FinancialGoal.target_date)))
    rows = [goals_svc.goal_summary(db, g) for g in goals]
    saved = sum(r["current_amount"] for r in rows)
    target = sum(r["target_amount"] for r in rows)
    return {
        "goals": rows,
        "totals": {"saved": f2(saved), "target": f2(target),
                   "progress_percent": round(saved / target * 100, 1) if target else 0.0,
                   "on_track": sum(1 for r in rows if r["status"] in ("on_track", "completed")), "count": len(rows)},
        "affordability": goals_svc.affordability(db, user.id, goals),
    }


@router.post("", status_code=201)
def create_goal(body: GoalCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump()
    initial = data.pop("current_amount")
    goal = FinancialGoal(user_id=user.id, initial_amount=initial, current_amount=initial, **data)
    db.add(goal)
    db.commit()
    return goals_svc.goal_summary(db, goal)


@router.get("/{goal_id}")
def get_goal(goal_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return goals_svc.goal_summary(db, get_owned(db, FinancialGoal, goal_id, user, "Goal"))


@router.patch("/{goal_id}")
def update_goal(goal_id: int, body: GoalUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    goal = get_owned(db, FinancialGoal, goal_id, user, "Goal")
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is None and k != "description":
            continue
        setattr(goal, k, v)
    db.commit()
    return goals_svc.goal_summary(db, goal)


@router.delete("/{goal_id}", response_model=Message)
def delete_goal(goal_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    goal = get_owned(db, FinancialGoal, goal_id, user, "Goal")
    db.delete(goal)
    db.commit()
    return Message(message="Goal deleted.")


@router.get("/{goal_id}/contributions", response_model=list[ContributionOut])
def list_contributions(goal_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    goal = get_owned(db, FinancialGoal, goal_id, user, "Goal")
    return list(db.scalars(select(GoalContribution).where(GoalContribution.goal_id == goal.id)
                           .order_by(GoalContribution.date.desc(), GoalContribution.id.desc())))


@router.post("/{goal_id}/contributions", status_code=201)
def add_contribution(goal_id: int, body: ContributionCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Record money you've set aside for this goal. FinPilot never moves money
    between accounts automatically."""
    goal = get_owned(db, FinancialGoal, goal_id, user, "Goal")
    db.add(GoalContribution(user_id=user.id, goal_id=goal.id, **body.model_dump()))
    goals_svc.recalc_goal(db, goal)
    db.commit()
    return goals_svc.goal_summary(db, goal)


@router.delete("/contributions/{contribution_id}", response_model=Message)
def delete_contribution(contribution_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = get_owned(db, GoalContribution, contribution_id, user, "Contribution")
    goal = db.get(FinancialGoal, c.goal_id)
    db.delete(c)
    goals_svc.recalc_goal(db, goal)
    db.commit()
    return Message(message="Contribution removed.")
