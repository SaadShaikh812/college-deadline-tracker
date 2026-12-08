"""Parse a WhatsApp "Export chat" .txt file into Message objects.

Two formats exist in the wild:

Android:  08/12/2026, 12:35 pm - Ayesha: Mid-1 from 15th Dec
          08/12/26, 12:35 - Ayesha: ...                       (24h phones)
iOS:      [08/12/26, 12:35:10 PM] Ayesha: Mid-1 from 15th Dec

A message can span several lines; any line that does NOT start with a
timestamp is a continuation of the previous message.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .models import Message

# Note: WhatsApp sometimes inserts a narrow no-break space ( ) before am/pm.
_ANDROID = re.compile(
    r"^(?P<date>\d{1,2}/\d{1,2}/\d{2,4}),\s(?P<time>\d{1,2}:\d{2}(?::\d{2})?)"
    r"(?:[\s ]?(?P<ampm>[aApP]\.?[mM]\.?))?\s-\s(?P<rest>.*)$"
)
_IOS = re.compile(
    r"^\[(?P<date>\d{1,2}/\d{1,2}/\d{2,4}),\s(?P<time>\d{1,2}:\d{2}(?::\d{2})?)"
    r"(?:[\s ]?(?P<ampm>[aApP]\.?[mM]\.?))?\]\s(?P<rest>.*)$"
)


def _detect_order(date_strings: Iterable[str]) -> str:
    """Work out whether a chat writes dates day-first or month-first.

    Phones set to India/UK write 15/8/26 ("dmy"); phones set to US English write
    8/15/26 ("mdy"). One number above 12 settles it for the whole file. If no date
    gives it away (e.g. only the 1st-12th of each month), assume day-first.
    """
    for d in date_strings:
        first, second = (int(p) for p in d.split("/")[:2])
        if first > 12:
            return "dmy"
        if second > 12:
            return "mdy"
    return "dmy"


def _to_datetime(date_s: str, time_s: str, ampm: str | None, order: str = "dmy") -> datetime:
    a, b, year = (int(p) for p in date_s.split("/"))
    day, month = (b, a) if order == "mdy" else (a, b)
    if year < 100:
        year += 2000
    parts = [int(p) for p in time_s.split(":")]
    hour, minute = parts[0], parts[1]
    second = parts[2] if len(parts) > 2 else 0
    if ampm:
        pm = ampm.lower().startswith("p")
        if hour == 12:
            hour = 0
        if pm:
            hour += 12
    return datetime(year, month, day, hour, minute, second)


def _split_sender(rest: str) -> tuple[str, str] | None:
    """'Ayesha: hello' -> ('Ayesha', 'hello'). System lines have no colon."""
    if ": " not in rest:
        return None
    sender, text = rest.split(": ", 1)
    return sender.strip(), text


def parse_lines(lines: Iterable[str], group: str) -> list[Message]:
    cleaned = [raw.rstrip("\n").lstrip("‎﻿") for raw in lines]   # strip invisible marks
    matches = [_ANDROID.match(ln) or _IOS.match(ln) for ln in cleaned]
    order = _detect_order(m.group("date") for m in matches if m)

    messages: list[Message] = []
    for line, m in zip(cleaned, matches):
        if m:
            split = _split_sender(m.group("rest"))
            if split is None:          # "Messages are end-to-end encrypted", joins, etc.
                continue
            sender, text = split
            if text.strip() in {"<Media omitted>", "image omitted", "This message was deleted"}:
                continue
            messages.append(
                Message(
                    sent_at=_to_datetime(m.group("date"), m.group("time"), m.group("ampm"), order),
                    sender=sender,
                    text=text,
                    source=f"whatsapp:{group}",
                )
            )
        elif messages and line.strip():
            messages[-1].text += "\n" + line   # continuation of a multi-line message
    return messages


def parse_file(path: str | Path, group: str | None = None) -> list[Message]:
    path = Path(path)
    # Export files are named "WhatsApp Chat with CSE-D.txt"
    if group is None:
        group = path.stem.replace("WhatsApp Chat with ", "").strip()
    with path.open(encoding="utf-8", errors="replace") as fh:
        return parse_lines(fh, group)
