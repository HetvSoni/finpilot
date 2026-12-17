"""Export the whole FinPilot database from the command line (no login needed; local machine access only).

Usage (from the backend folder, with the virtualenv active):
    python -m scripts.export_data              # Excel workbook, one sheet per table
    python -m scripts.export_data --format csv # zip of CSV files
    python -m scripts.export_data --user demo@example.com   # just one user's data

Files are written to backend/exports/ (git-ignored). Password hashes are never exported.
"""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from app.database.session import SessionLocal, init_db
from app.models import User
from app.services import export as export_svc

EXPORT_DIR = Path(__file__).resolve().parents[1] / "exports"


def main() -> None:
    parser = argparse.ArgumentParser(description="Export FinPilot data to Excel or CSV.")
    parser.add_argument("--format", choices=["xlsx", "csv"], default="xlsx")
    parser.add_argument("--user", help="Only export this user's data (email).")
    args = parser.parse_args()

    init_db()
    with SessionLocal() as db:
        user_id, label = None, "database"
        if args.user:
            user = db.scalar(select(User).where(User.email == args.user.lower()))
            if not user:
                raise SystemExit(f"No user with email {args.user}")
            user_id, label = user.id, f"user-{user.id}"
        data = export_svc.collect(db, user_id=user_id)

    EXPORT_DIR.mkdir(exist_ok=True)
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    if args.format == "xlsx":
        path = EXPORT_DIR / f"finpilot-{label}-{stamp}.xlsx"
        path.write_bytes(export_svc.to_xlsx(data, "FinPilot database export"))
    else:
        path = EXPORT_DIR / f"finpilot-{label}-{stamp}.zip"
        path.write_bytes(export_svc.to_csv_zip(data))
    print(f"Exported {sum(len(r) for _, _, r in data)} rows from {len(data)} tables to {path}")


if __name__ == "__main__":
    main()
