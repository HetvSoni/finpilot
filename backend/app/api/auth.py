from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.core.rate_limit import rate_limit
from app.core.security import create_access_token, hash_password, verify_password
from app.database.session import get_db
from app.models import User, UserProfile
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.schemas.common import Message

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
auth_limit = rate_limit("auth", lambda: get_settings().auth_rate_limit_per_minute)

INVALID = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password.")


def _set_session_cookie(response: Response, user: User) -> None:
    settings = get_settings()
    token, expires_in = create_access_token(user.id, user.token_version)
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=expires_in,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )


def _authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(func.lower(User.email) == email.lower()))
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        raise INVALID
    user.last_login_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return user


@router.post("/register", response_model=UserOut, status_code=201, dependencies=[Depends(auth_limit)])
def register(body: RegisterRequest, response: Response, db: Session = Depends(get_db)):
    """Create an account and start a session."""
    if db.scalar(select(User.id).where(func.lower(User.email) == body.email.lower())):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    user = User(email=body.email.lower(), full_name=body.full_name, password_hash=hash_password(body.password))
    user.profile = UserProfile()
    db.add(user)
    db.commit()
    db.refresh(user)
    _set_session_cookie(response, user)
    return user


@router.post("/login", response_model=UserOut, dependencies=[Depends(auth_limit)])
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)):
    """Sign in. The session token is stored in an httpOnly, SameSite=Strict cookie."""
    user = _authenticate(db, body.email, body.password)
    _set_session_cookie(response, user)
    return user


@router.post("/demo-login", response_model=UserOut, dependencies=[Depends(auth_limit)])
def demo_login(response: Response, db: Session = Depends(get_db)):
    """Sign in to the preconfigured demo account (fictional data)."""
    settings = get_settings()
    user = db.scalar(select(User).where(User.email == settings.demo_email, User.is_demo.is_(True)))
    if not user:
        from seed.demo_data import seed_demo_user

        user = seed_demo_user(db)
        db.commit()
    _set_session_cookie(response, user)
    return user


@router.post("/token", response_model=TokenResponse, dependencies=[Depends(auth_limit)], include_in_schema=True)
def token_for_api_clients(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """OAuth2 password flow for Swagger UI's *Authorize* button / API clients."""
    user = _authenticate(db, form.username, form.password)
    token, expires_in = create_access_token(user.id, user.token_version)
    return TokenResponse(access_token=token, expires_in=expires_in)


@router.post("/logout", response_model=Message)
def logout(response: Response):
    settings = get_settings()
    response.delete_cookie(settings.session_cookie_name, path="/", samesite="strict", httponly=True,
                           secure=settings.cookie_secure)
    return Message(message="Signed out.")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
