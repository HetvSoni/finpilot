"""Export FinPilot data to Excel (.xlsx) or CSV (zipped, one file per table).

Two scopes:
  * user  - only the signed-in user's own rows (Settings -> Download my data)
  * admin - every table, every user (Admin page / CLI), for inspecting the demo database

Password hashes and token versions are never exported in either scope.
Money columns are exported as decimal dollars (the database stores integer cents).
"""
from __future__ import annotations

import csv
import io
import zipfile
from datetime import date, datetime
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import Table, func, or_, select
from sqlalchemy.orm import Session

from app.database.session import Base

SENSITIVE_COLUMNS = {"users": {"password_hash", "token_version"}, "plaid_items": {"access_token_enc", "cursor"}}

# Friendly sheet order: people first, then money, then supporting tables.
TABLE_ORDER = [
    "users", "user_profiles", "bank_accounts", "transactions", "transaction_categories",
    "budgets", "budget_categories", "credit_cards", "credit_payments", "loans", "loan_repayments",
    "financial_goals", "goal_contributions", "payment_reminders", "financial_insights",
    "ai_conversations", "ai_messages",
]


def _tables() -> list[Table]:
    from app import models  # noqa: F401  (registers all models)

    tables = {t.name: t for t in Base.metadata.sorted_tables}
    ordered = [tables[n] for n in TABLE_ORDER if n in tables]
    return ordered + [t for n, t in tables.items() if n not in TABLE_ORDER]


def _columns(table: Table):
    hidden = SENSITIVE_COLUMNS.get(table.name, set())
    return [c for c in table.columns if c.name not in hidden]


def _query(table: Table, user_id: int | None):
    cols = _columns(table)
    stmt = select(*cols)
    if user_id is not None:
        if table.name == "users":
            stmt = stmt.where(table.c.id == user_id)
        elif table.name == "transaction_categories":  # shared defaults + the user's own
            stmt = stmt.where(or_(table.c.user_id.is_(None), table.c.user_id == user_id))
        elif table.name == "budget_categories":
            budgets = Base.metadata.tables["budgets"]
            stmt = stmt.where(table.c.budget_id.in_(select(budgets.c.id).where(budgets.c.user_id == user_id)))
        elif "user_id" in table.c:
            stmt = stmt.where(table.c.user_id == user_id)
        else:  # unknown table without ownership: never leak it in a user export
            return cols, None
    if "id" in table.c:
        stmt = stmt.order_by(table.c.id)
    return cols, stmt


def collect(db: Session, user_id: int | None = None) -> list[tuple[str, list[str], list[list]]]:
    """Return [(table_name, headers, rows)] for the requested scope."""
    out = []
    for table in _tables():
        cols, stmt = _query(table, user_id)
        rows = [list(r) for r in db.execute(stmt).all()] if stmt is not None else []
        out.append((table.name, [c.name for c in cols], rows))
    return out


def _cell(v):
    if isinstance(v, Decimal):
        return float(v)
    return v


def to_xlsx(data: list[tuple[str, list[str], list[list]]], title: str) -> bytes:
    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    summary.append([title])
    summary["A1"].font = Font(bold=True, size=14)
    summary.append([f"Exported {datetime.now():%Y-%m-%d %H:%M}. All financial data in FinPilot is simulated demo data."])
    summary.append(["Money columns are in dollars. Password hashes are never exported."])
    summary.append([])
    summary.append(["Table", "Rows"])
    for c in summary[5]:
        c.font = Font(bold=True)
    for name, _, rows in data:
        summary.append([name, len(rows)])
    summary.column_dimensions["A"].width = 28
    summary.column_dimensions["B"].width = 10

    header_fill = PatternFill("solid", fgColor="E8EEF8")
    for name, headers, rows in data:
        ws = wb.create_sheet(name[:31])
        ws.append(headers)
        for c in ws[1]:
            c.font = Font(bold=True)
            c.fill = header_fill
        for row in rows:
            ws.append([_cell(v) for v in row])
        ws.freeze_panes = "A2"
        for i, h in enumerate(headers, start=1):
            width = max([len(h)] + [len(str(r[i - 1])) for r in rows[:200] if r[i - 1] is not None])
            ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 8), 48)
            sample = next((r[i - 1] for r in rows if r[i - 1] is not None), None)
            fmt = ("#,##0.00" if isinstance(sample, Decimal) else "yyyy-mm-dd hh:mm" if isinstance(sample, datetime)
                   else "yyyy-mm-dd" if isinstance(sample, date) else None)
            if fmt:
                for (cell,) in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                    cell.number_format = fmt
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_csv_zip(data: list[tuple[str, list[str], list[list]]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, headers, rows in data:
            s = io.StringIO()
            w = csv.writer(s)
            w.writerow(headers)
            for row in rows:
                w.writerow(["" if v is None else (v.isoformat() if isinstance(v, (date, datetime)) else v) for v in row])
            zf.writestr(f"{name}.csv", s.getvalue().encode("utf-8-sig"))  # BOM so Excel opens UTF-8 correctly
    return buf.getvalue()


def table_counts(db: Session) -> list[dict]:
    return [{"table": t.name, "rows": db.scalar(select(func.count()).select_from(t)) or 0} for t in _tables()]
