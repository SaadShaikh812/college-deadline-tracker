"""Load config.yaml (falls back to sensible defaults if it doesn't exist)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .extractor import DEFAULT_ROLL_PATTERN, ExtractorConfig


@dataclass
class Config:
    timezone: str = "Asia/Kolkata"
    calendar_id: str = "primary"
    chats_dir: str = "chats"
    gmail_query: str | None = None
    extractor: ExtractorConfig = field(default_factory=ExtractorConfig)


def load(path: str | Path = "config.yaml") -> Config:
    p = Path(path)
    if not p.exists():
        return Config()
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return Config(
        timezone=data.get("timezone", "Asia/Kolkata"),
        calendar_id=data.get("calendar_id", "primary"),
        chats_dir=data.get("chats_dir", "chats"),
        gmail_query=data.get("gmail_query"),
        extractor=ExtractorConfig(
            my_roll=data.get("my_roll"),
            roll_pattern=data.get("roll_pattern", DEFAULT_ROLL_PATTERN),
            subjects={str(k).lower(): v for k, v in (data.get("subjects") or {}).items()},
        ),
    )
