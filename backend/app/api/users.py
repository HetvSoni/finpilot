from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.api.auth import _set_session_cookie
from app.core.deps import get_current_user
from app.core.security import hash_password, verify_password
from app.database.session import get_db
from app.models import User, UserProfile
from app.schemas.auth import ChangePasswordRequest, UserOut, UserUpdate
from app.schemas.common import Message

router = APIRouter(prefix="/api/users", tags=["Users & settings"])


@router.get("/me", response_model=UserOut)
def get_profile(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_profile(body: UserUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    if "full_name" in data and data["full_name"]:
        user.full_name = data.pop("full_name")
    data.pop("full_name", None)
    if user.profile is None:
        user.profile = UserProfile()
    for k, v in data.items():
        if v is not None or k == "occupation":
            setattr(user.profile, k, v)
    db.commit()
    db.refresh(user)
    return user


@router.post("/me/password", response_model=Message)
def change_password(body: ChangePasswordRequest, response: Response,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.is_demo:
        raise HTTPException(status_code=403, detail="The shared demo account's password can't be changed. Register your own account to try this.")
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Your current password is incorrect.")
    if body.current_password == body.new_password:
        raise HTTPException(status_code=400, detail="The new password must be different from the current one.")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # signs out other sessions
    db.commit()
    _set_session_cookie(response, user)
    return Message(message="Password updated. Other sessions have been signed out.")


@router.post("/me/reset-demo", response_model=Message)
def reset_demo(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Restore the demo account's original sample data."""
    if not user.is_demo:
        raise HTTPException(status_code=403, detail="Only the demo account can be reset.")
    from seed.demo_data import reset_demo_data

    reset_demo_data(db, user)
    db.commit()
    return Message(message="Demo data has been restored.")
