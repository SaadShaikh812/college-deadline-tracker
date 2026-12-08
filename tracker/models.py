"""Core data shapes used everywhere in the tracker.

Every source (WhatsApp export, Gmail, ...) produces `Message` objects.
The extractor turns a `Message` into zero or one `Deadline`.
The calendar sink only ever sees `Deadline` objects.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class Kind(str, Enum):
    EXAM = "exam"
    ASSIGNMENT = "assignment"
    LAB = "lab"
    ROLL_LIST = "roll_list"
    OTHER = "other"


@dataclass
class Message:
    """One message from any source, normalised."""

    sent_at: datetime          # when the message was sent (used to resolve "tomorrow")
    sender: str
    text: str
    source: str                # e.g. "whatsapp:CSE-D" or "gmail:classroom"


@dataclass
class Deadline:
    """Something that should end up on the calendar."""

    title: str
    due: datetime
    kind: Kind
    source: str
    original_text: str
    all_day: bool = True       # True when no time was mentioned
    mentions_me: bool = False  # True when my roll number is in a roll list
    roll_numbers: list[str] = field(default_factory=list)

    @property
    def uid(self) -> str:
        """Stable id so the same deadline is never added to the calendar twice.

        Built from the date + kind + a normalised slice of the text, so the same
        announcement forwarded to two groups still maps to one event.
        """
        norm = " ".join(self.original_text.lower().split())[:120]
        key = f"{self.due.date().isoformat()}|{self.kind.value}|{norm}"
        return hashlib.sha1(key.encode()).hexdigest()[:16]
