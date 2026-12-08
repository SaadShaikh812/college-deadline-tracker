from datetime import date, datetime

import pytest

from tracker.dates import find_date, find_time

SENT = datetime(2026, 12, 8, 12, 0)   # a Tuesday


@pytest.mark.parametrize("text, expected", [
    ("submit by 15/12", date(2026, 12, 15)),
    ("exam on 15/12/2026", date(2026, 12, 15)),
    ("exam on 15-12-26", date(2026, 12, 15)),
    ("15th Dec", date(2026, 12, 15)),
    ("15 December 2027", date(2027, 12, 15)),
    ("Dec 15th", date(2026, 12, 15)),
    ("fee last date 5th Jan", date(2027, 1, 5)),      # next year
    ("tomorrow", date(2026, 12, 9)),
    ("tmrw", date(2026, 12, 9)),
    ("day after tomorrow", date(2026, 12, 10)),
    ("today", date(2026, 12, 8)),
    ("viva on friday", date(2026, 12, 11)),
    ("on tuesday", date(2026, 12, 15)),               # same weekday -> next week
    ("from 15th Dec to 20th Dec", date(2026, 12, 15)),  # first mention wins
])
def test_find_date(text, expected):
    assert find_date(text, SENT) == expected


@pytest.mark.parametrize("text", [
    "roll no 1604-24-733-045",   # roll numbers are not dates
    "read unit 2-3",            # ranges are not dates
    "good morning",
    "at 10.30am",               # a time, not 10 October
])
def test_no_date(text):
    assert find_date(text, SENT) is None


@pytest.mark.parametrize("text, expected", [
    ("before 4pm", (16, 0)),
    ("at 10:30 AM", (10, 30)),
    ("9.30am", (9, 30)),
    ("12 pm", (12, 0)),
    ("12am", (0, 0)),
    ("14:00", (14, 0)),
    ("by midnight", (23, 59)),
    ("no time here", None),
])
def test_find_time(text, expected):
    assert find_time(text) == expected
