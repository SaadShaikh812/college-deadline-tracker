"""One shared OAuth login for Gmail + Calendar.

First run opens a browser window so you can sign in and allow access.
The resulting token is cached in token.json, so later runs are silent.
Both files are git-ignored: never commit them.
"""
from __future__ import annotations

from pathlib import Path

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",      # read-only: we never send or delete mail
    "https://www.googleapis.com/auth/calendar.events",     # create/read events only
]


def get_credentials(credentials_file: str = "credentials.json", token_file: str = "token.json"):
    # Imported lazily so the rest of the project works without Google libraries installed.
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds = None
    if Path(token_file).exists():
        creds = Credentials.from_authorized_user_file(token_file, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not Path(credentials_file).exists():
                raise SystemExit(
                    f"Missing {credentials_file}. Download an OAuth 'Desktop app' client from "
                    "Google Cloud Console (see README → Google setup)."
                )
            flow = InstalledAppFlow.from_client_secrets_file(credentials_file, SCOPES)
            creds = flow.run_local_server(port=0)
        Path(token_file).write_text(creds.to_json())
    return creds
