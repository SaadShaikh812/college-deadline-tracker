# 📅 College Deadline Tracker

Stop scrolling 300 WhatsApp messages to find when the assignment is due.

This tool reads your **class WhatsApp group exports** and **Google Classroom emails**, finds exams, assignments, lab submissions and roll-number lists, and puts them on **Google Calendar** with reminders.

```
📱 WhatsApp Chat with CSE-D.txt: 9 messages

WHEN                  TYPE        SOURCE                TITLE
---------------------------------------------------------------------------------
Thu 10 Dec  04:00 PM  assignment  whatsapp:CSE-D        📌 DENM assignment 3 has to be submitted by 10th Dec before 4pm
Fri 11 Dec            exam        whatsapp:CSE-D        📝 [SP] Python viva on friday
Tue 15 Dec            exam        whatsapp:CSE-D        📝 Mid-1 — 15/12 - DENM
Wed 16 Dec            exam        whatsapp:CSE-D        📝 Mid-1 — 16/12 - Engineering Physics
Mon 07 Dec            roll_list   whatsapp:CSE-D        ⚠️ YOU'RE ON THIS LIST — 📋 shortage of attendance, meet HOD on Monday
```

## Features

- **Understands how classmates actually type:** `15/12`, `15th Dec`, `tmrw 9.30am`, `day after tomorrow`, `on friday`, `before 4pm`, all read relative to when the message was sent
- **Timetables → one event per row** (`Mid-1 timetable:` followed by a dated line per subject)
- **Roll-number lists:** flags the message if *your* roll number is in it (attendance shortage, detention, lab batches…)
- **Google Classroom:** reads "Due: Dec 10, 11:59 PM" from Classroom notification emails
- **No duplicates:** each event carries a hidden id, so running it daily never double-adds, and the same notice forwarded to two groups becomes one event
- **Colour-coded events with reminders:** exams 🔴 (3 days + 1 day before), assignments 🟡, labs 🟢, roll lists 🟠
- **Safe by default:** preview only, until you pass `--push`
- **`.ics` export:** import into any calendar app with zero Google setup

## How it works

```
WhatsApp .txt ─┐
               ├─► Message ─► extractor (keywords + dates) ─► Deadline ─┬─► Google Calendar
Classroom mail ┘                                                       └─► .ics file
```

| File | Job |
|---|---|
| `tracker/whatsapp_parser.py` | Parses Android + iOS chat exports, joins multi-line messages, drops system/media lines |
| `tracker/dates.py` | Regex date/time finder (relative dates, year inference, avoids roll-number / time false positives) |
| `tracker/extractor.py` | Keyword classification, timetable splitting, roll-list detection, subject tags |
| `tracker/gmail_source.py` | Gmail API → Classroom emails → `Message` |
| `tracker/calendar_sink.py` | `Deadline` → Google Calendar events (deduped) or `.ics` |
| `tracker/cli.py` | Command-line interface |

## Quick start (no Google account needed)

```bash
git clone https://github.com/<you>/college-deadline-tracker.git
cd college-deadline-tracker
pip install -r requirements.txt
cp config.example.yaml config.yaml        # put your roll number + subjects in here

python -m tracker samples/*.txt --include-past          # try it on the sample chat
python -m tracker samples/*.txt --include-past --ics deadlines.ics
```

### Using your real chats

1. In WhatsApp, open the group → ⋮ → **More → Export chat → Without media**
2. Save the `.txt` into the `chats/` folder (keep the default name, e.g. `WhatsApp Chat with CSE-D.txt`; the group name is read from it)
3. Run `python -m tracker`

## Google setup (for `--gmail` and `--push`)

1. Go to [Google Cloud Console](https://console.cloud.google.com/) → create a project
2. **APIs & Services → Library** → enable **Gmail API** and **Google Calendar API**
3. **OAuth consent screen** → External → add your own Gmail as a **test user**
4. **Credentials → Create credentials → OAuth client ID → Desktop app** → download the JSON as `credentials.json` into the project folder
5. Run:

```bash
python -m tracker --gmail            # preview (browser opens once to sign in)
python -m tracker --gmail --push     # add to Google Calendar
```

> `credentials.json` and `token.json` are in `.gitignore`. **Never commit them.**

Tip: create a separate **College** calendar in Google Calendar and put its Calendar ID in `config.yaml`. Then you can hide or show all college events with one click.

## Tests

```bash
pytest -q        # 40 tests: date parsing, both chat formats, timetables, roll lists, Gmail parsing, calendar events
```

## Roadmap / ideas

- [ ] Run automatically every evening (cron / Windows Task Scheduler / GitHub Actions)
- [ ] Telegram group support (just add another source that produces `Message`s)
- [ ] Use an LLM as a fallback for messages the regex can't understand
- [ ] Update an event when a date is postponed ("Mid-1 postponed to 20th")

## License

MIT
