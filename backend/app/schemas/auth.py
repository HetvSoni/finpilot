from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator

from app.schemas.common import ORMModel


def _strong(pw: str) -> str:
    if len(pw) < 8:
        raise ValueError("Password must be at least 8 characters.")
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        raise ValueError("Password must include at least one letter and one number.")
    return pw


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    password: Annotated[str, Field(max_length=128)]

    _pw = field_validator("password")(_strong)


class LoginRequest(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(min_length=1, max_length=128)]


class ChangePasswordRequest(BaseModel):
    current_password: Annotated[str, Field(min_length=1, max_length=128)]
    new_password: Annotated[str, Field(max_length=128)]

    _pw = field_validator("new_password")(_strong)


class ProfileOut(ORMModel):
    currency: str
    occupation: str | None
    budget_warning_threshold: int
    notify_budget_alerts: bool
    notify_payment_reminders: bool
    reminder_days_before: int


class UserOut(ORMModel):
    id: int
    email: str
    full_name: str
    is_demo: bool
    is_admin: bool = False
    created_at: datetime
    profile: ProfileOut | None


class UserUpdate(BaseModel):
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)] | None = None
    occupation: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    budget_warning_threshold: Annotated[int, Field(ge=50, le=100)] | None = None
    notify_budget_alerts: bool | None = None
    notify_payment_reminders: bool | None = None
    reminder_days_before: Annotated[int, Field(ge=1, le=30)] | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
