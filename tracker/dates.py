"""Turn casual chat dates/times into real dates, relative to when a message was sent.

Handles things classmates actually type:
    15/12, 15/12/2026, 15.12.26, 15-12-2026
    15th Dec, 15 December 2026, Dec 15, December 15th
    today, tonight, tomorrow, tmrw, tmr, day after tomorrow
    monday, on Fri, this friday, next monday
    10am, 10 am, 10:30 AM, 10.30am, 14:00, midnight, noon
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
WEEKDAYS = {
    "mon": 0, "monday": 0, "tue": 1, "tues": 1, "tuesday": 1, "wed": 2,
    "wednesday": 2, "thu": 3, "thur": 3, "thurs": 3, "thursday": 3, "fri": 4,
    "friday": 4, "sat": 5, "saturday": 5, "sun": 6, "sunday": 6,
}

_MONTH_ALT = "|".join(sorted(MONTHS, key=len, reverse=True))
_WD_ALT = "|".join(sorted(WEEKDAYS, key=len, reverse=True))
_ORD = r"(?:st|nd|rd|th)?"

# 15/12, 15/12/2026, 15.12.26 — "/" or "." for two-part dates; "-" only with a year
# (so "Unit 2-3" or roll numbers like 1604-24-733-045 are NOT read as dates).
# The time-guard stops "10.30am" being read as 10 October.
_NUMERIC = re.compile(
    r"(?<![\d\-/.])(?P<d>\d{1,2})(?P<sep>[/.\-])(?P<m>\d{1,2})"
    r"(?:(?P=sep)(?P<y>\d{4}|\d{2}))?(?![\d\-/])(?!\s?[ap]\.?m\b)",
    re.I,
)
_DAY_MONTH = re.compile(
    rf"\b(?P<d>\d{{1,2}}){_ORD}\s*(?:of\s+)?(?P<mon>{_MONTH_ALT})\.?\b(?:,?\s*(?P<y>\d{{4}}))?",
    re.I,
)
_MONTH_DAY = re.compile(
    rf"\b(?P<mon>{_MONTH_ALT})\.?\s+(?P<d>\d{{1,2}}){_ORD}\b(?:,?\s*(?P<y>\d{{4}}))?",
    re.I,
)
_RELATIVE = re.compile(
    r"\b(?P<w>day\s+after\s+tomorrow|day\s+after\s+tmrw|tomorrow|tmrw|tmr|tmw|today|tdy|tonight)\b",
    re.I,
)
_WEEKDAY = re.compile(rf"\b(?P<next>next\s+)?(?P<wd>{_WD_ALT})\b", re.I)

_TIME_12 = re.compile(r"\b(?P<h>\d{1,2})(?:[:.](?P<m>\d{2}))?\s?(?P<ap>[ap])\.?m\.?\b", re.I)
_TIME_24 = re.compile(r"(?<![\d/.\-])(?P<h>[01]?\d|2[0-3]):(?P<m>[0-5]\d)(?![\d/])")
_TIME_WORD = re.compile(r"\b(?P<w>midnight|noon|eod|end of (?:the )?day)\b", re.I)


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _infer_year(month: int, day: int, ref: date) -> date | None:
    """No year given: pick the occurrence that makes sense.

    A message on 8 Dec saying "5th Jan" means next January. But "2nd Dec" in that
    same message is a recent past date, so it stays in this year.
    """
    cand = _safe_date(ref.year, month, day)
    if cand is None:
        return None
    if cand < ref - timedelta(days=60):
        cand = _safe_date(ref.year + 1, month, day)
    return cand


def find_date(text: str, sent_at: datetime) -> date | None:
    """Return the first date mentioned in `text`, or None."""
    ref = sent_at.date()
    found: list[tuple[int, date]] = []   # (position in text, date)

    for m in _NUMERIC.finditer(text):
        d, mo = int(m["d"]), int(m["m"])
        if m["sep"] == "-" and not m["y"]:
            continue
        if m["y"]:
            y = int(m["y"])
            y = y + 2000 if y < 100 else y
            dt = _safe_date(y, mo, d)
        else:
            dt = _infer_year(mo, d, ref)
        if dt:
            found.append((m.start(), dt))

    for rx in (_DAY_MONTH, _MONTH_DAY):
        for m in rx.finditer(text):
            mo = MONTHS[m["mon"].lower()]
            d = int(m["d"])
            dt = _safe_date(int(m["y"]), mo, d) if m["y"] else _infer_year(mo, d, ref)
            if dt:
                found.append((m.start(), dt))

    for m in _RELATIVE.finditer(text):
        w = " ".join(m["w"].lower().split())
        if w.startswith("day after"):
            off = 2
        elif w in {"today", "tdy", "tonight"}:
            off = 0
        else:
            off = 1
        found.append((m.start(), ref + timedelta(days=off)))

    for m in _WEEKDAY.finditer(text):
        target = WEEKDAYS[m["wd"].lower()]
        ahead = (target - ref.weekday()) % 7 or 7   # "monday" said on a Monday = next week
        found.append((m.start(), ref + timedelta(days=ahead)))

    if not found:
        return None
    found.sort(key=lambda p: p[0])   # earliest mention wins ("from 15th Dec to 20th Dec" -> 15th)
    return found[0][1]


def find_time(text: str) -> tuple[int, int] | None:
    """Return (hour, minute) of the first time mentioned, or None."""
    hits: list[tuple[int, tuple[int, int]]] = []
    for m in _TIME_12.finditer(text):
        h = int(m["h"])
        if not 1 <= h <= 12:
            continue
        mi = int(m["m"] or 0)
        h = h % 12 + (12 if m["ap"].lower() == "p" else 0)
        hits.append((m.start(), (h, mi)))
    for m in _TIME_24.finditer(text):
        hits.append((m.start(), (int(m["h"]), int(m["m"]))))
    for m in _TIME_WORD.finditer(text):
        w = m["w"].lower()
        hits.append((m.start(), (12, 0) if w == "noon" else (23, 59)))
    if not hits:
        return None
    hits.sort(key=lambda p: p[0])
    return hits[0][1]
