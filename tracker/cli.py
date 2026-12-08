"""Command-line entry point.

    python -m tracker                       # preview deadlines from chats/ (nothing is written)
    python -m tracker --gmail               # ...plus Google Classroom emails
    python -m tracker --ics deadlines.ics   # export a calendar file (no Google setup needed)
    python -m tracker --gmail --push        # actually add events to Google Calendar
"""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from . import config as config_mod
from .calendar_sink import push, write_ics
from .extractor import extract_all
from .models import Deadline
from .whatsapp_parser import parse_file


def _print_table(deadlines: list[Deadline]) -> None:
    if not deadlines:
        print("No upcoming deadlines found.")
        return
    print(f"\n{'WHEN':<22}{'TYPE':<12}{'SOURCE':<22}TITLE")
    print("-" * 100)
    for d in deadlines:
        when = d.due.strftime("%a %d %b") + ("" if d.all_day else d.due.strftime("  %I:%M %p"))
        print(f"{when:<22}{d.kind.value:<12}{d.source[:20]:<22}{d.title}")
    print(f"\n{len(deadlines)} deadline(s).")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tracker", description="College Deadline Tracker")
    ap.add_argument("chats", nargs="*", help="WhatsApp export .txt files (default: every .txt in chats_dir)")
    ap.add_argument("-c", "--config", default="config.yaml")
    ap.add_argument("--gmail", action="store_true", help="also read Google Classroom emails")
    ap.add_argument("--push", action="store_true", help="add events to Google Calendar")
    ap.add_argument("--ics", metavar="FILE", help="write an .ics calendar file")
    ap.add_argument("--include-past", action="store_true", help="keep deadlines that already passed")
    args = ap.parse_args(argv)

    cfg = config_mod.load(args.config)

    # 1. Collect messages -------------------------------------------------
    files = [Path(p) for p in args.chats] or sorted(Path(cfg.chats_dir).glob("*.txt"))
    messages = []
    for f in files:
        msgs = parse_file(f)
        print(f"📱 {f.name}: {len(msgs)} messages")
        messages += msgs

    creds = None
    if args.gmail or args.push:
        from .google_auth import get_credentials
        creds = get_credentials()
    if args.gmail:
        from .gmail_source import DEFAULT_QUERY, fetch_messages
        mail = fetch_messages(creds, cfg.gmail_query or DEFAULT_QUERY, tz=cfg.timezone)
        print(f"📧 Classroom emails: {len(mail)}")
        messages += mail

    if not messages:
        print("Nothing to scan. Put WhatsApp exports in the chats/ folder or use --gmail.")
        return 1

    # 2. Extract -----------------------------------------------------------
    deadlines = extract_all(messages, cfg.extractor)
    if not args.include_past:
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        deadlines = [d for d in deadlines if d.due >= today]
    _print_table(deadlines)

    # 3. Output ------------------------------------------------------------
    if args.ics:
        write_ics(deadlines, args.ics, cfg.timezone)
        print(f"🗓️  Wrote {args.ics}")
    if args.push:
        added, skipped = push(deadlines, creds, cfg.calendar_id, cfg.timezone)
        print(f"✅ Google Calendar: {added} added, {skipped} already there")
    elif not args.ics:
        print("(Preview only. Add --push to send to Google Calendar, or --ics FILE to export.)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
