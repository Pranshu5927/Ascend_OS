"""Fetch emails received since the last refresh, skipping ones already processed."""

from datetime import datetime, timedelta, timezone

from ascend.db.models import EmailSync, Job, ProcessedEmail, Status
from ascend.db.session import session
from ascend.gmail.client import HistoryExpired, Message
from ascend.gmail.prefilter import company_tokens, relevant

OPEN = (Status.drafted, Status.applied, Status.assessment, Status.interview, Status.needs_review)


def tracked_companies() -> list[str]:
    with session() as s:
        return [j.company for j in s.query(Job).filter(Job.status.in_(OPEN), Job.company.isnot(None))]


def _since_date() -> str:
    with session() as s:
        first = s.query(Job.created_at).order_by(Job.created_at).first()
    start = (first[0] if first else datetime.now(timezone.utc)) - timedelta(days=1)
    return start.strftime("%Y/%m/%d")


def fetch_new(gmail, limit: int) -> tuple[list[tuple[Message, str]], dict]:
    """Returns ([(message, why_relevant)], info). Does not mark anything processed."""
    with session() as s:
        sync = s.query(EmailSync).filter_by(user_id=1).one_or_none()
        history = sync.history_id if sync else None
    method = "history"
    try:
        ids = gmail.ids_since_history(history) if history else None
    except HistoryExpired:
        ids = None
    if ids is None:
        method = "date_query"
        ids = gmail.search(f"after:{_since_date()}", limit * 5)
    with session() as s:
        done = {r.gmail_id for r in s.query(ProcessedEmail.gmail_id).filter(ProcessedEmail.gmail_id.in_(ids))}
    tokens = company_tokens(tracked_companies())
    kept, ignored = [], []
    remaining = [i for i in ids if i not in done]
    while remaining and len(kept) < limit:
        message_id = remaining.pop(0)
        msg = gmail.get(message_id)
        if why := relevant(msg, tokens):
            kept.append((msg, why))
        else:
            ignored.append(message_id)
    truncated = bool(remaining)
    # When the limit cut the list short, keep the old cursor so the rest is fetched next time.
    return kept, {"method": method, "fetched": len(ids), "already_processed": len(done),
                  "ignored_by_prefilter": len(ignored), "ignored_ids": ignored, "truncated": truncated,
                  "next_history_id": None if truncated else gmail.history_id()}


def mark_processed(results: dict[str, dict], ignored: list[str], next_history_id: str | None) -> None:
    """Record every email this refresh looked at, and move the history cursor forward."""
    with session() as s:
        for gmail_id, r in results.items():
            if not s.query(ProcessedEmail).filter_by(gmail_id=gmail_id).first():
                s.add(ProcessedEmail(gmail_id=gmail_id, **r))
        for gmail_id in ignored:
            if not s.query(ProcessedEmail).filter_by(gmail_id=gmail_id).first():
                s.add(ProcessedEmail(gmail_id=gmail_id, category="no_match"))
        sync = s.query(EmailSync).filter_by(user_id=1).one_or_none() or EmailSync(user_id=1)
        s.add(sync)
        if next_history_id:
            sync.history_id = next_history_id
        sync.last_synced_at = datetime.now(timezone.utc)
        s.commit()
