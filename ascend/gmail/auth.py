"""One-time Gmail sign-in (read-only). Opens a browser, then stores the token in storage/.

    .venv/Scripts/python -m ascend.gmail.auth

Needs data/private/gmail_client.json: an OAuth client of type "Desktop app" from Google Cloud,
with the Gmail API enabled. See README.md.
"""

import sys

from ascend.config import get_settings

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


class GmailNotConnected(Exception):
    pass


def credentials():
    """Stored credentials, refreshed if expired. Raises GmailNotConnected if sign-in is needed."""
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    path = get_settings().gmail_token_file
    if not path.exists():
        raise GmailNotConnected("Gmail is not connected. Run: python -m ascend.gmail.auth")
    creds = Credentials.from_authorized_user_file(str(path), SCOPES)
    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError as e:
            raise GmailNotConnected("Gmail access expired or was revoked. Run: python -m ascend.gmail.auth") from e
        path.write_text(creds.to_json(), encoding="utf-8")
    if not creds.valid:
        raise GmailNotConnected("Gmail credentials are not valid. Run: python -m ascend.gmail.auth")
    return creds


def main() -> int:
    from google_auth_oauthlib.flow import InstalledAppFlow

    s = get_settings()
    if not s.gmail_client_file.exists():
        print(f"Missing {s.gmail_client_file}. Download the OAuth desktop client JSON from Google Cloud there.",
              file=sys.stderr)
        return 1
    flow = InstalledAppFlow.from_client_secrets_file(str(s.gmail_client_file), SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent")
    s.storage_dir.mkdir(parents=True, exist_ok=True)
    s.gmail_token_file.write_text(creds.to_json(), encoding="utf-8")
    print(f"Gmail connected (read-only). Token saved to {s.gmail_token_file}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
