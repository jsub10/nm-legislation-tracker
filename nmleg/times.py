"""Mountain-time parsing for the many ways hearing times are written."""
import datetime as dt
import re
from zoneinfo import ZoneInfo

MT = ZoneInfo("America/Denver")


def clock(text):
    """'1:30 pm or after floor', '8 am', '9:00', '8:30a.m.' -> time or None."""
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(a|p)?\.?\s*m?\b", (text or "").lower())
    if not m or not (m[2] or m[3]):
        return None
    hour, minute = int(m[1]) % 12, int(m[2] or 0)
    if hour > 23 or minute > 59:
        return None
    # No committee meets before 7 am, so a bare 1:30 means afternoon.
    if m[3] == "p" or (not m[3] and hour < 7):
        hour += 12
    return dt.time(hour, minute)


def floats(text):
    """True when the start depends on the floor session or the chair."""
    return bool(re.search(r"floor|call of|½|1/2|min", (text or "").lower()))


def at(date, text):
    t = clock(text)
    return dt.datetime.combine(date, t, MT) if t else None


def show(when):
    return when.strftime("%a %b %-d, %-I:%M %p")
