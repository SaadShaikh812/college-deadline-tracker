"""Write Deadlines to Google Calendar (or to an .ics file that any calendar app can import)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from .models import Deadline, Kind

# Google Calendar colour ids: 11 = red, 5 = yellow, 2 = green, 6 = orange
COLORS = {Kind.EXAM: "11", Kind.ASSIGNMENT: "5", Kind.LAB: "2", Kind.ROLL_LIST: "6", Kind.OTHER: "8"}
UID_KEY = "cdt_uid"   # stored in each event's private extended properties


def to_event(dl: Deadline, tz: str = "Asia/Kolkata") -> dict:
    desc = f"From {dl.source}\n\n{dl.original_text}"
    if dl.roll_numbers:
        desc += "\n\nRoll numbers: " + ", ".join(dl.roll_numbers)
    ev: dict = {
        "summary": dl.title,
        "description": desc,
        "colorId": COLORS[dl.kind],
        "extendedProperties": {"private": {UID_KEY: dl.uid}},
    }
    if dl.all_day:
        ev["start"] = {"date": dl.due.date().isoformat()}
        ev["end"] = {"date": (dl.due.date() + timedelta(days=1)).isoformat()}
        # All-day reminders count back from midnight: 900 min = 9 am the day before.
        reminders = [{"method": "popup", "minutes": 900}]
        if dl.kind == Kind.EXAM:
            reminders.append({"method": "popup", "minutes": 900 + 2 * 24 * 60})  # also 3 days before
    else:
        ev["start"] = {"dateTime": dl.due.isoformat(), "timeZone": tz}
        ev["end"] = {"dateTime": (dl.due + timedelta(hours=1)).isoformat(), "timeZone": tz}
        reminders = [{"method": "popup", "minutes": 24 * 60}, {"method": "popup", "minutes": 120}]
    ev["reminders"] = {"useDefault": False, "overrides": reminders}
    return ev


def push(deadlines: list[Deadline], creds, calendar_id: str = "primary",
         tz: str = "Asia/Kolkata") -> tuple[int, int]:
    """Insert events that aren't already there. Returns (added, skipped)."""
    from googleapiclient.discovery import build

    svc = build("calendar", "v3", credentials=creds, cache_discovery=False)
    added = skipped = 0
    for dl in deadlines:
        existing = svc.events().list(
            calendarId=calendar_id,
            privateExtendedProperty=f"{UID_KEY}={dl.uid}",
            maxResults=1,
            showDeleted=False,
        ).execute()
        if existing.get("items"):
            skipped += 1
            continue
        svc.events().insert(calendarId=calendar_id, body=to_event(dl, tz)).execute()
        added += 1
    return added, skipped


# ---------------------------------------------------------------------------
# .ics export: works with no Google setup at all (import into any calendar app)
# ---------------------------------------------------------------------------
def _ics_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", r"\;").replace(",", r"\,").replace("\n", r"\n")


def write_ics(deadlines: list[Deadline], path: str | Path, tz: str = "Asia/Kolkata") -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//college-deadline-tracker//EN",
             "CALSCALE:GREGORIAN"]
    for dl in deadlines:
        lines += ["BEGIN:VEVENT", f"UID:{dl.uid}@college-deadline-tracker", f"DTSTAMP:{stamp}"]
        if dl.all_day:
            lines += [f"DTSTART;VALUE=DATE:{dl.due:%Y%m%d}",
                      f"DTEND;VALUE=DATE:{dl.due + timedelta(days=1):%Y%m%d}"]
        else:
            lines += [f"DTSTART;TZID={tz}:{dl.due:%Y%m%dT%H%M%S}",
                      f"DTEND;TZID={tz}:{dl.due + timedelta(hours=1):%Y%m%dT%H%M%S}"]
        lines += [f"SUMMARY:{_ics_escape(dl.title)}",
                  f"DESCRIPTION:{_ics_escape(dl.original_text)}",
                  f"CATEGORIES:{dl.kind.value}",
                  "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Reminder", "TRIGGER:-P1D", "END:VALARM",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    Path(path).write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
