"""Decide whether a Message contains a deadline, and build Deadline objects.

Rule of thumb: a message must mention a deadline-ish KEYWORD *and* a DATE.
Chit-chat like "see you tomorrow" has a date but no keyword, so it is ignored.

Timetables ("15/12 DENM\n16/12 Physics\n...") produce one Deadline per dated line.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, time

from .dates import find_date, find_time
from .models import Deadline, Kind, Message

# Order matters: the first kind whose keywords match wins.
KEYWORDS: dict[Kind, list[str]] = {
    Kind.EXAM: [
        r"exams?", r"mid[\s\-]?(?:1|2|i|ii|term|sem)?s?", r"sessionals?", r"internals?",
        r"quiz(?:zes)?", r"tests?", r"viva", r"cie",
    ],
    Kind.LAB: [r"lab(?:oratory)?s?", r"practicals?", r"records?", r"observation"],
    Kind.ASSIGNMENT: [
        r"assignments?", r"submi(?:t|ssion|tted)", r"deadline", r"due", r"last\s+date",
        r"project", r"reports?", r"presentation", r"seminar", r"fee(?:s)?", r"registration",
    ],
}
_KW_RX = {k: re.compile(r"\b(?:" + "|".join(v) + r")\b", re.I) for k, v in KEYWORDS.items()}

ICONS = {
    Kind.EXAM: "📝",
    Kind.LAB: "🧪",
    Kind.ASSIGNMENT: "📌",
    Kind.ROLL_LIST: "📋",
    Kind.OTHER: "🗓️",
}

DEFAULT_ROLL_PATTERN = r"\b\d{4}-\d{2}-\d{3}-\d{3}\b"   # e.g. 1604-24-733-045 (Osmania-style)
_ROLL_HINT = re.compile(r"\broll\s*(?:no|nos|numbers?)\b|\bfollowing\s+students\b|\bdetained\b|\bshortage\b", re.I)


@dataclass
class ExtractorConfig:
    my_roll: str | None = None                 # e.g. "1604-24-733-045"
    roll_pattern: str = DEFAULT_ROLL_PATTERN
    subjects: dict[str, str] = field(default_factory=dict)   # {"denm": "DENM", "phy": "Physics"}


def classify(text: str) -> Kind | None:
    for kind, rx in _KW_RX.items():
        if rx.search(text):
            return kind
    return None


def _clean_title(line: str, limit: int = 70) -> str:
    line = re.sub(r"[*_~]", "", line)           # WhatsApp bold/italic markers
    line = " ".join(line.split())
    return line if len(line) <= limit else line[: limit - 1] + "…"


def _subject_tag(text: str, subjects: dict[str, str]) -> str | None:
    for key, label in subjects.items():
        if re.search(rf"\b{re.escape(key)}\b", text, re.I):
            return label
    return None


def _build(text_for_date: str, full_text: str | None, kind: Kind, msg: Message,
           cfg: ExtractorConfig, title_line: str) -> Deadline | None:
    d = find_date(text_for_date, msg.sent_at)
    if d is None:
        return None
    t = find_time(text_for_date)
    due = datetime.combine(d, time(*t)) if t else datetime.combine(d, time(0, 0))
    subj = _subject_tag(text_for_date, cfg.subjects)
    if subj is None and full_text:
        subj = _subject_tag(full_text, cfg.subjects)
    title = _clean_title(title_line)
    if subj and subj.lower() not in title.lower():
        title = f"[{subj}] {title}"
    return Deadline(
        title=f"{ICONS[kind]} {title}",
        due=due,
        kind=kind,
        source=msg.source,
        original_text=text_for_date,
        all_day=t is None,
    )


def extract(msg: Message, cfg: ExtractorConfig | None = None) -> list[Deadline]:
    cfg = cfg or ExtractorConfig()
    text = msg.text

    # --- Roll-number lists -------------------------------------------------
    rolls = re.findall(cfg.roll_pattern, text)
    if len(rolls) >= 3 or (rolls and _ROLL_HINT.search(text)):
        mentions_me = bool(cfg.my_roll and cfg.my_roll in rolls)
        kind = classify(text) or Kind.ROLL_LIST
        # Strip roll numbers before looking for dates so they can't be misread.
        text_wo_rolls = re.sub(cfg.roll_pattern, " ", text)
        dl = _build(text_wo_rolls, text_wo_rolls, kind, msg, cfg,
                    text_wo_rolls.strip().splitlines()[0] if text_wo_rolls.strip() else "Roll list")
        if dl is None and mentions_me:
            # No date, but you're on the list -> remind on the day it was posted.
            dl = Deadline(title="", due=datetime.combine(msg.sent_at.date(), time(0, 0)),
                          kind=kind, source=msg.source, original_text=text)
            dl.title = f"{ICONS[Kind.ROLL_LIST]} " + _clean_title(text_wo_rolls.strip().splitlines()[0] or "Roll list")
        if dl is None:
            return []
        dl.roll_numbers = rolls
        dl.mentions_me = mentions_me
        dl.original_text = text
        if mentions_me:
            dl.title = "⚠️ YOU'RE ON THIS LIST — " + dl.title
        return [dl]

    # --- Normal announcements ----------------------------------------------
    kind = classify(text)
    if kind is None:
        return []

    lines = [ln for ln in text.splitlines() if ln.strip()]
    dated = [ln for ln in lines if find_date(ln, msg.sent_at)]

    if len(dated) >= 2:
        # Looks like a timetable: one event per dated line, keyword taken from the whole message.
        # Use an undated first line ("Mid-1 timetable:") as a header for every row.
        header = ""
        if lines and lines[0] not in dated:
            header = re.sub(r"\b(time\s*table|schedule)\b|[:\-]+\s*$", "", lines[0], flags=re.I).strip(" :-")
        out = []
        for ln in dated:
            line_kind = classify(ln) or kind
            title = f"{header} — {ln.strip()}" if header else ln
            # full_text=None: in a timetable each row names its own subject.
            dl = _build(ln, None, line_kind, msg, cfg, title)
            if dl:
                out.append(dl)
        return out

    dl = _build(text, text, kind, msg, cfg, lines[0] if lines else text)
    return [dl] if dl else []


def extract_all(messages, cfg: ExtractorConfig | None = None) -> list[Deadline]:
    """Run extract() over many messages and de-duplicate by uid."""
    seen: dict[str, Deadline] = {}
    for m in messages:
        for dl in extract(m, cfg):
            seen.setdefault(dl.uid, dl)
    return sorted(seen.values(), key=lambda d: d.due)
