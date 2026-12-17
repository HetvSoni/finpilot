"""Custom column types.

Money is stored as integer cents in SQLite (exact, no float drift) and exposed
to Python as ``Decimal`` with two decimal places.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import Integer
from sqlalchemy.types import TypeDecorator


class Money(TypeDecorator):
    impl = Integer
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return int((Decimal(str(value)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return (Decimal(int(value)) / 100).quantize(Decimal("0.01"))


class Percent(Money):
    """Percentages such as an APR (e.g. 22.99) stored as integer hundredths."""

    cache_ok = True
