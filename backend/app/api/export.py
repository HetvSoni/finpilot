"""Data export (Excel / CSV) for users, and a database overview + full export for the local admin."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_admin_user, get_current_user
from app.database.session import get_db
from app.models import BankAccount, Transaction, User
from app.services import export as export_svc

router = APIRouter(prefix="/api/export", tags=["Export"])
admin_router = APIRouter(prefix="/api/admin", tags=["Admin"])


class Format(str, Enum):
    xlsx = "xlsx"
    csv = "csv"


def _file(data, fmt: Format, stem: str, title: str) -> Response:
    stamp = f"{datetime.now():%Y%m%d-%H%M}"
    if fmt is Format.xlsx:
        body, media, ext = export_svc.to_xlsx(data, title), \
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    else:
        body, media, ext = export_svc.to_csv_zip(data), "application/zip", "zip"
    return Response(body, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{stem}-{stamp}.{ext}"'})


@router.get("/me", summary="Download all of my own data")
def export_my_data(format: Format = Query(Format.xlsx), user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    data = export_svc.collect(db, user_id=user.id)
    return _file(data, format, "finpilot-my-data", f"FinPilot data export for {user.full_name}")


def _database_file() -> Path | None:
    url = get_settings().database_url
    if url.startswith("sqlite:///"):
        return Path(url.removeprefix("sqlite:///")).resolve()
    return None


@admin_router.get("/overview", summary="Database location, table row counts and users")
def admin_overview(_: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    path = _database_file()
    if path:
        # Fold the write-ahead log into the main file so finpilot.db alone holds everything
        # (handy when copying it or opening it in DB Browser for SQLite).
        db.execute(text("PRAGMA wal_checkpoint(TRUNCATE)"))
    acc =dict(db.execute(select(BankAccount.user_id, func.count()).group_by(BankAccount.user_id)).all())
    txn = dict(db.execute(select(Transaction.user_id, func.count()).group_by(Transaction.user_id)).all())
    users = [{
        "id": u.id, "email": u.email, "full_name": u.full_name, "is_demo": u.is_demo, "is_admin": u.is_admin,
        "created_at": u.created_at, "last_login_at": u.last_login_at,
        "accounts": acc.get(u.id, 0), "transactions": txn.get(u.id, 0),
    } for u in db.scalars(select(User).order_by(User.id))]
    return {
        "database": {
            "engine": "SQLite",
            "path": str(path) if path else None,
            "size_bytes": sum(f.stat().st_size for f in (path, Path(f"{path}-wal"), Path(f"{path}-shm")) if f.exists())
            if path else None,
        },
        "tables": export_svc.table_counts(db),
        "users": users,
    }


@admin_router.get("/export", summary="Download the whole database (all users, all tables)")
def admin_export(format: Format = Query(Format.xlsx), _: User = Depends(get_admin_user),
                 db: Session = Depends(get_db)):
    data = export_svc.collect(db, user_id=None)
    return _file(data, format, "finpilot-database", "FinPilot full database export (admin)")
