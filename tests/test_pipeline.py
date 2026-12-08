import base64
from datetime import datetime
from pathlib import Path

from tracker.calendar_sink import to_event, write_ics
from tracker.extractor import ExtractorConfig, extract, extract_all
from tracker.gmail_source import email_to_message
from tracker.models import Kind, Message
from tracker.whatsapp_parser import parse_file, parse_lines

SAMPLE = Path(__file__).parent.parent / "samples" / "WhatsApp Chat with CSE-D.txt"
CFG = ExtractorConfig(my_roll="1604-24-733-045", subjects={"python": "SP"})


def msg(text, when=datetime(2026, 12, 8, 12, 0)):
    return Message(sent_at=when, sender="CR", text=text, source="test")


# --- WhatsApp parser -----------------------------------------------------------
def test_parses_android_and_ios_formats():
    lines = [
        "08/12/2026, 12:35 pm - Ayesha: hello",
        "[08/12/26, 9:05:10 PM] Rahul: hi",
        "08/12/26, 18:20 - Sir: 24h phone",
    ]
    out = parse_lines(lines, "g")
    assert [m.sender for m in out] == ["Ayesha", "Rahul", "Sir"]
    assert out[1].sent_at == datetime(2026, 12, 8, 21, 5, 10)
    assert out[2].sent_at.hour == 18


def test_us_date_order_detected():
    # iPhone set to US English: month/day/year. "8/15/26" can only be 15 August.
    lines = [
        "[8/1/26, 1:19:05 PM] CR: first",
        "[8/15/26, 9:00:00 AM] CR: second",
    ]
    out = parse_lines(lines, "g")
    assert out[0].sent_at == datetime(2026, 8, 1, 13, 19, 5)
    assert out[1].sent_at == datetime(2026, 8, 15, 9, 0, 0)


def test_day_first_order_detected():
    lines = ["15/08/2026, 9:00 am - CR: a", "01/09/2026, 9:00 am - CR: b"]
    out = parse_lines(lines, "g")
    assert [m.sent_at.date() for m in out] == [datetime(2026, 8, 15).date(), datetime(2026, 9, 1).date()]


def test_mixed_styles_across_files():
    # One run can mix a US-style iPhone export and an Indian-style Android export:
    # the order is decided per file, so neither affects the other.
    us = parse_lines(["[8/15/26, 9:00:00 AM] CR: a"], "iphone")
    india = parse_lines(["15/08/2026, 9:00 am - CR: b"], "android")
    assert us[0].sent_at == india[0].sent_at == datetime(2026, 8, 15, 9, 0)


def test_ambiguous_dates_default_to_day_first():
    out = parse_lines(["03/04/2026, 9:00 am - CR: a"], "g")
    assert out[0].sent_at.date() == datetime(2026, 4, 3).date()   # 3 April, not 4 March


def test_multiline_and_system_lines():
    lines = [
        "08/12/2026, 9:00 am - Messages and calls are end-to-end encrypted.",
        "08/12/2026, 9:01 am - CR: line one",
        "line two",
        "08/12/2026, 9:02 am - X: <Media omitted>",
    ]
    out = parse_lines(lines, "g")
    assert len(out) == 1
    assert out[0].text == "line one\nline two"


def test_group_name_from_filename():
    assert parse_file(SAMPLE)[0].source == "whatsapp:CSE-D"


# --- Extractor -----------------------------------------------------------------
def test_chitchat_ignored():
    assert extract(msg("see you all tomorrow")) == []


def test_assignment_with_time():
    [d] = extract(msg("DENM assignment submit by 10th Dec before 4pm"))
    assert d.kind == Kind.ASSIGNMENT
    assert d.due == datetime(2026, 12, 10, 16, 0)
    assert not d.all_day


def test_timetable_splits_into_rows():
    out = extract(msg("Mid-1 timetable:\n15/12 - DENM\n16/12 - Physics"))
    assert [d.due.day for d in out] == [15, 16]
    assert all(d.kind == Kind.EXAM for d in out)
    assert out[0].title.startswith("📝 Mid-1 — 15/12")


def test_roll_list_mentions_me():
    text = "Following roll numbers meet HOD on Monday:\n1604-24-733-012\n1604-24-733-045\n1604-24-733-101"
    [d] = extract(msg(text), CFG)
    assert d.mentions_me
    assert "YOU'RE ON THIS LIST" in d.title
    assert len(d.roll_numbers) == 3


def test_roll_list_not_me():
    text = "Following roll numbers meet HOD on Monday:\n1604-24-733-012\n1604-24-733-013\n1604-24-733-101"
    [d] = extract(msg(text), CFG)
    assert not d.mentions_me


def test_subject_tag():
    [d] = extract(msg("Python viva on friday"), CFG)
    assert d.title.startswith("📝 [SP]")


def test_duplicates_collapse():
    a = msg("DENM assignment due 10/12")
    b = Message(sent_at=a.sent_at, sender="Other", text="DENM assignment due 10/12", source="other-group")
    assert len(extract_all([a, b])) == 1


def test_sample_chat_end_to_end():
    out = extract_all(parse_file(SAMPLE), CFG)
    assert len(out) == 9
    assert sum(d.mentions_me for d in out) == 1


# --- Gmail ---------------------------------------------------------------------
def test_classroom_email():
    body = "Hi Saad,\nNew assignment posted\nDue: Dec 10, 11:59 PM\nGoogle LLC"
    raw = {
        "internalDate": str(int(datetime(2026, 12, 2, 10, 0).timestamp() * 1000)),
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [{"name": "Subject", "value": 'New assignment: "DENM Assignment 3"'}],
            "parts": [{"mimeType": "text/plain",
                       "body": {"data": base64.urlsafe_b64encode(body.encode()).decode()}}],
        },
    }
    m = email_to_message(raw, tz="UTC")
    [d] = extract(m)
    assert d.due.date().isoformat() == "2026-12-10"
    assert (d.due.hour, d.due.minute) == (23, 59)


# --- Calendar ------------------------------------------------------------------
def test_event_shape():
    [d] = extract(msg("Physics exam 15/12"))
    ev = to_event(d)
    assert ev["start"] == {"date": "2026-12-15"}
    assert ev["end"] == {"date": "2026-12-16"}
    assert ev["extendedProperties"]["private"]["cdt_uid"] == d.uid
    assert ev["colorId"] == "11"


def test_ics(tmp_path):
    out = tmp_path / "x.ics"
    write_ics(extract_all(parse_file(SAMPLE), CFG), out)
    text = out.read_text(encoding="utf-8")
    assert text.count("BEGIN:VEVENT") == 9
