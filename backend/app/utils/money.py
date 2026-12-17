from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def D(value) -> Decimal:
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def q2(value) -> Decimal:
    return D(value).quantize(CENT, rounding=ROUND_HALF_UP)


def f2(value) -> float:
    """Round to cents and return a float for JSON responses."""
    return float(q2(value))


def pct(part, whole, digits: int = 1) -> float:
    whole = D(whole)
    if whole == 0:
        return 0.0
    return round(float(D(part) / whole * 100), digits)


def fmt_money(value) -> str:
    v = q2(value)
    sign = "-" if v < 0 else ""
    return f"{sign}${abs(v):,.2f}"


def add_months(d: date, months: int) -> date:
    import calendar

    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    day = min(d.day, calendar.monthrange(y, m)[1])
    return date(y, m, day)


def month_bounds(year: int, month: int) -> tuple[date, date]:
    import calendar

    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def months_between(start: date, end: date) -> int:
    """Whole calendar months from start to end (end month counted if day reached)."""
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    return months


def day_in_month(year: int, month: int, day: int) -> date:
    import calendar

    return date(year, month, min(day, calendar.monthrange(year, month)[1]))
