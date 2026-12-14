"""Template helpers (the "V" in MVC): filters and globals for Jinja pages."""

from datetime import date, datetime, time, timezone
from decimal import Decimal

from fipconnect.services.metrics import PH_TIME, local_today
from fipconnect.services.security import csrf_token

_MONTHS = ["January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"]


def ph_datetime(value):
    """A stored moment in Philippine time (naive values are UTC), or None."""
    if not isinstance(value, datetime):
        return None
    moment = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return moment.astimezone(PH_TIME)


def _as_date(value):
    if isinstance(value, datetime):
        return ph_datetime(value).date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def date_ph(value):
    """Nov 16, 2027"""
    day = _as_date(value)
    return "" if day is None else f"{_MONTHS[day.month - 1][:3]} {day.day}, {day.year}"


def date_long(value):
    """Sat, Nov 29, 2026"""
    day = _as_date(value)
    if day is None:
        return ""
    weekday = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][day.weekday()]
    return f"{weekday}, {date_ph(day)}"


def time_ph(value):
    """3:42 PM (Philippine time); empty for plain dates."""
    moment = value if isinstance(value, time) else ph_datetime(value)
    if moment is None:
        return ""
    hour = moment.hour % 12 or 12
    return f"{hour}:{moment.minute:02d} {'AM' if moment.hour < 12 else 'PM'}"


def datetime_ph(value):
    """Nov 29, 2026 · 3:42 PM (Philippine time)"""
    moment = ph_datetime(value)
    return "" if moment is None else f"{date_ph(moment)} · {time_ph(moment)}"


def iso_ph(value):
    """2026-11-29T15:42:00+08:00, for <time datetime>."""
    moment = ph_datetime(value)
    return "" if moment is None else moment.replace(microsecond=0).isoformat()


def _count(number, unit):
    return f"{number} {unit}{'' if number == 1 else 's'} ago"


def time_ago(value, now=None):
    """just now / 5 minutes ago / 2 hours ago / yesterday / 3 days ago / ..."""
    moment = ph_datetime(value)
    if moment is None:
        return ""
    seconds = ((now or datetime.now(timezone.utc)) - moment).total_seconds()
    if seconds < 60:
        return "just now"  # also a clock a little ahead
    minutes, hours, days = int(seconds // 60), int(seconds // 3600), int(seconds // 86400)
    if minutes < 60:
        return _count(minutes, "minute")
    if hours < 24:
        return _count(hours, "hour")
    if days < 2:
        return "yesterday"
    if days < 30:
        return _count(days, "day")
    if days < 365:
        return _count(days // 30, "month")
    return _count(days // 365, "year")


def month_ph(value):
    """November 2027"""
    day = _as_date(value)
    return "" if day is None else f"{_MONTHS[day.month - 1]} {day.year}"


def month_short(value):
    """Nov 27 (used on analytics bars)"""
    day = _as_date(f"{value}-01" if isinstance(value, str) and len(value) == 7 else value)
    return "" if day is None else f"{_MONTHS[day.month - 1][:3]} {str(day.year)[2:]}"


def peso(value):
    """₱12,000 — centavos only when not zero; — for no amount."""
    if value is None or value == "":
        return "—"
    amount = Decimal(str(value)).quantize(Decimal("0.01"))
    if amount == amount.to_integral_value():
        return f"₱{int(amount):,}"
    return f"₱{amount:,.2f}"


def register_views(app):
    app.jinja_env.filters.update(
        date_ph=date_ph, date_long=date_long, month_ph=month_ph, month_short=month_short, peso=peso,
        time_ph=time_ph, datetime_ph=datetime_ph, iso_ph=iso_ph, time_ago=time_ago,
    )
    # "today" in pages is the Philippine date, matching the booking rules.
    app.jinja_env.globals.update(csrf_token=csrf_token, today=local_today)
