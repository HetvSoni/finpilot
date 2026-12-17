from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.models.base import TimestampMixin


class PlaidItem(TimestampMixin, Base):
    """One Plaid Sandbox connection ("Item") = one institution the user linked.

    The Plaid access token is stored ENCRYPTED (Fernet) and is never returned by the API,
    written to logs or included in exports.
    """

    __tablename__ = "plaid_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[str] = mapped_column(String(100), unique=True)
    access_token_enc: Mapped[str] = mapped_column(Text)
    institution_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    institution_name: Mapped[str] = mapped_column(String(120))
    cursor: Mapped[str | None] = mapped_column(Text, nullable=True)  # /transactions/sync position
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
