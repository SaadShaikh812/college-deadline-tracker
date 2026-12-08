"""Fetch Google Classroom notification emails and turn them into Messages.

Classroom emails look roughly like:
    Subject: New assignment: "DENM Assignment 3"
    Body:    ...  Due: Dec 10, 11:59 PM  ...

We keep only the subject + the "Due" line, because the rest of the email
(footers, links, "posted on" dates) would confuse the date finder.
"""
from __future__ import annotations

import base64
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from .models import Message

DEFAULT_QUERY = "from:(no-reply@classroom.google.com OR classroom.google.com) newer_than:30d"
_DUE_LINE = re.compile(r"^\s*Due\b.*$", re.I | re.M)


def _body_text(payload: dict) -> str:
    """Walk the MIME tree and return the first text/plain part."""
    if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", "replace")
    for part in payload.get("parts", []) or []:
        txt = _body_text(part)
        if txt:
            return txt
    return ""


def email_to_message(raw: dict, tz: str = "Asia/Kolkata") -> Message:
    headers = {h["name"].lower(): h["value"] for h in raw["payload"].get("headers", [])}
    subject = headers.get("subject", "")
    body = _body_text(raw["payload"])
    due = _DUE_LINE.search(body)
    text = subject + ("\n" + due.group(0).strip() if due else "")
    sent_at = datetime.fromtimestamp(int(raw["internalDate"]) / 1000, ZoneInfo(tz)).replace(tzinfo=None)
    sender = headers.get("from", "Classroom")
    return Message(sent_at=sent_at, sender=sender, text=text, source="gmail:classroom")


def fetch_messages(creds, query: str = DEFAULT_QUERY, max_results: int = 100,
                   tz: str = "Asia/Kolkata") -> list[Message]:
    from googleapiclient.discovery import build

    svc = build("gmail", "v1", credentials=creds, cache_discovery=False)
    out: list[Message] = []
    req = svc.users().messages().list(userId="me", q=query, maxResults=max_results)
    while req is not None and len(out) < max_results:
        resp = req.execute()
        for ref in resp.get("messages", []):
            raw = svc.users().messages().get(userId="me", id=ref["id"], format="full").execute()
            out.append(email_to_message(raw, tz))
        req = svc.users().messages().list_next(req, resp)
    return out
