from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if settings.database_url.startswith("sqlite") else {},
)


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_connection, _record):  # pragma: no cover - driver hook
    if settings.database_url.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _add_missing_columns() -> None:
    """Tiny forward-only migration for databases created by an earlier version of FinPilot."""
    from sqlalchemy import inspect, text

    plaid_link = {"plaid_account_id": "VARCHAR(100)", "plaid_item_id": "INTEGER REFERENCES plaid_items(id) ON DELETE SET NULL"}
    added = {
        "users": {"is_admin": "BOOLEAN NOT NULL DEFAULT 0"},
        "bank_accounts": plaid_link,
        "credit_cards": plaid_link,
        "loans": plaid_link,
        "transactions": {"plaid_transaction_id": "VARCHAR(100)"},
    }
    insp = inspect(engine)
    with engine.begin() as conn:
        for table, cols in added.items():
            existing = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in cols.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def init_db() -> None:
    """Create tables (idempotent) and make sure the default categories exist."""
    from app import models  # noqa: F401  (registers all models)
    from app.services.categories import ensure_default_categories

    Base.metadata.create_all(bind=engine)
    _add_missing_columns()
    with SessionLocal() as db:
        ensure_default_categories(db)
        db.commit()
