"""A thin wrapper over the Gmail API: only the few read-only calls the refresh needs.

Tests use a fake with the same methods.
"""

import base64
import re
from dataclasses import dataclass, field
from email.utils import parseaddr, parsedate_to_datetime
from html import unescape

MAX_BODY_CHARS = 6000


class HistoryExpired(Exception):
    """The stored history id is too old; fall back to a date query."""


@dataclass
class Message:
    id: str
    thread_id: str
    sender: str  # "Name <a@b.com>"
    sender_email: str
    subject: str
    date: str  # ISO 8601
    snippet: str
    body: str
    labels: list[str] = field(default_factory=list)

    @property
    def sender_domain(self) -> str:
        return self.sender_email.rsplit("@", 1)[-1].lower() if "@" in self.sender_email else ""


def _decode(data: str) -> str:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")


def _html_text(html: str) -> str:
    html = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    text = re.sub(r"<(br|/p|/div|/tr|/li)[^>]*>", "\n", html, flags=re.I)
    return unescape(re.sub(r"<[^>]+>", " ", text))


def body_text(payload: dict) -> str:
    """Plain text of a message: text/plain parts if any, otherwise text/html converted to text."""
    plain, html = [], []

    def walk(part):
        mime, data = part.get("mimeType", ""), part.get("body", {}).get("data")
        if data and mime == "text/plain":
            plain.append(_decode(data))
        elif data and mime == "text/html":
            html.append(_html_text(_decode(data)))
        for sub in part.get("parts", []) or []:
            walk(sub)

    walk(payload)
    text = "\n".join(plain) if plain else "\n".join(html)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()[:MAX_BODY_CHARS]


def parse(raw: dict) -> Message:
    headers = {h["name"].lower(): h["value"] for h in raw.get("payload", {}).get("headers", [])}
    sender = headers.get("from", "")
    try:
        date = parsedate_to_datetime(headers["date"]).isoformat()
    except (KeyError, TypeError, ValueError):
        date = ""
    return Message(id=raw["id"], thread_id=raw.get("threadId", ""), sender=sender,
                   sender_email=parseaddr(sender)[1].lower(), subject=headers.get("subject", ""), date=date,
                   snippet=unescape(raw.get("snippet", "")), body=body_text(raw.get("payload", {})),
                   labels=raw.get("labelIds", []))


class Gmail:
    def __init__(self, creds):
        from googleapiclient.discovery import build
        self.api = build("gmail", "v1", credentials=creds, cache_discovery=False).users()

    def history_id(self) -> str:
        return str(self.api.getProfile(userId="me").execute()["historyId"])

    def ids_since_history(self, start: str) -> list[str]:
        from googleapiclient.errors import HttpError
        ids, token = [], None
        try:
            while True:
                r = self.api.history().list(userId="me", startHistoryId=start, historyTypes=["messageAdded"],
                                            pageToken=token).execute()
                for h in r.get("history", []):
                    ids += [m["message"]["id"] for m in h.get("messagesAdded", [])]
                token = r.get("nextPageToken")
                if not token:
                    return list(dict.fromkeys(ids))
        except HttpError as e:
            if e.resp.status == 404:
                raise HistoryExpired() from e
            raise

    def search(self, query: str, limit: int) -> list[str]:
        ids, token = [], None
        while len(ids) < limit:
            r = self.api.messages().list(userId="me", q=query, pageToken=token, maxResults=min(100, limit)).execute()
            ids += [m["id"] for m in r.get("messages", [])]
            token = r.get("nextPageToken")
            if not token:
                break
        return ids[:limit]

    def get(self, message_id: str) -> Message:
        return parse(self.api.messages().get(userId="me", id=message_id, format="full").execute())
