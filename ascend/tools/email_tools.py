"""Email-agent tools: list new job emails, find the application one is about, update its status.

Code guards every change: the quote must be in the email, the job must be one find_application
matched to that email, statuses only move forward on their own, and low confidence only suggests.
"""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ascend.agent.state import RunState
from ascend.db.models import Event, Job, Status
from ascend.db.session import session
from ascend.gmail.prefilter import ATS_DOMAINS, company_tokens
from ascend.gmail.sync import OPEN, fetch_new
from ascend.tools.common import untrusted
from ascend.tools.registry import Tool, ToolError

RANK = {Status.drafted: 0, Status.needs_review: 0, Status.processing: 0, Status.applied: 1,
        Status.assessment: 2, Status.interview: 3, Status.offer: 4}
FROM_EMAIL = ("applied", "assessment", "interview", "offer", "rejected", "withdrawn", "no_response")
EXCERPT_CHARS = 1500


def _norm(text: str) -> str:
    text = text.lower().replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", text).strip()


def _emails(state: RunState) -> dict:
    return state.artifacts.setdefault("emails", {})


def _message(state: RunState, email_id: str):
    item = _emails(state).get(email_id)
    if item is None:
        known = ", ".join(list(_emails(state))[:10]) or "none (call list_new_emails first)"
        raise ToolError(f"Unknown email id '{email_id}'. Known ids: {known}.")
    return item[0]


# --- list_new_emails ------------------------------------------------------------------------------

def list_run(_args, state: RunState) -> dict:
    gmail = state.artifacts.get("gmail")
    if gmail is None:
        raise ToolError("Gmail is not connected. Finish and tell the user to connect it.")
    kept, info = fetch_new(gmail, state.settings.max_emails_per_refresh)
    _emails(state).update({m.id: (m, why) for m, why in kept})
    state.artifacts["sync_info"] = info
    return {
        "new_job_emails": [{"email_id": m.id, "from": m.sender, "subject": m.subject, "date": m.date,
                            "snippet": m.snippet[:200], "why_relevant": why} for m, why in kept],
        "ignored_by_prefilter": info["ignored_by_prefilter"], "more_waiting": info["truncated"],
        "next": "For each email, call find_application. If there are none, finish." if kept else
                "No new job emails. Finish.",
    }


# --- find_application -----------------------------------------------------------------------------

class FindArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email_id: str


def rank_jobs(msg, jobs: list[Job]) -> list[dict]:
    text = _norm(f"{msg.subject} {msg.body}")
    ats = any(msg.sender_domain == d or msg.sender_domain.endswith("." + d) for d in ATS_DOMAINS)
    out = []
    for job in jobs:
        tokens = company_tokens([job.company])
        reasons, score = [], 0
        if tokens and any(t in msg.sender_domain for t in tokens):
            score += 3
            reasons.append("sender domain is the company's")
        if tokens and any(re.search(rf"\b{re.escape(t)}\b", text) for t in tokens):
            score += 2
            reasons.append("company named in the email")
        role_words = {w for w in re.findall(r"[a-z]{4,}", (job.role or "").lower())} - {"senior", "data", "with"}
        hits = sorted(w for w in role_words if re.search(rf"\b{w}\b", text))
        if hits:
            score += min(2, len(hits))
            reasons.append(f"role words: {', '.join(hits[:4])}")
        if ats and score:
            score += 1
            reasons.append("sent by an applicant tracking system")
        if score:
            out.append({"job_id": job.id, "company": job.company, "role": job.role, "status": job.status,
                        "score": score, "reasons": reasons})
    return sorted(out, key=lambda x: -x["score"])[:3]


def find_run(args: FindArgs, state: RunState) -> dict:
    msg = _message(state, args.email_id)
    with session() as s:
        jobs = s.query(Job).filter(Job.status.in_(OPEN)).all()
    candidates = rank_jobs(msg, jobs)
    state.artifacts.setdefault("candidates", {})[args.email_id] = {c["job_id"] for c in candidates}
    return {
        "email_id": args.email_id,
        "candidates": candidates,
        "email": untrusted(f"email from {msg.sender}", f"Subject: {msg.subject}\n\n{msg.body[:EXCERPT_CHARS]}"),
        "next": "If one candidate clearly matches and the email changes its status, call update_status with a "
                "quote copied from the email. If none match, or it changes nothing, move on." if candidates else
                "No open application matches this email. Move on to the next email.",
    }


# --- update_status --------------------------------------------------------------------------------

class UpdateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_id: int
    email_id: str
    status: Literal["applied", "assessment", "interview", "offer", "rejected", "withdrawn", "no_response"]
    evidence_quote: str = Field(min_length=8, description="Words copied exactly from the email that show the status")
    confidence: float = Field(ge=0, le=1, description="How sure you are, 0-1")
    note: str = Field(max_length=300, description="One sentence for the job's comment log")


def allowed(current: str, new: str) -> bool:
    """Statuses move forward on their own; a rejection or an offer can follow anything."""
    if new in ("rejected", "offer"):
        return current not in ("rejected", "offer", "withdrawn")
    if new in ("withdrawn", "no_response"):
        return current in RANK
    return current in RANK and RANK.get(new, -1) > RANK[current]


def update_run(args: UpdateArgs, state: RunState) -> dict:
    msg = _message(state, args.email_id)
    if _norm(args.evidence_quote) not in _norm(f"{msg.subject}\n{msg.body}"):
        raise ToolError("evidence_quote is not in the email. Copy the exact words from the email text.")
    with session() as s:
        job = s.get(Job, args.job_id)
        current = job.status
        if current == args.status:
            kind, applied = "email", False
            text = f"Email confirms status {current}: {args.note}"
        elif allowed(current, args.status) and args.confidence >= state.settings.email_apply_confidence:
            kind, applied = "status_change", True
            text = f"Status: {current} -> {args.status} (from email). {args.note}"
            job.status = args.status
            if args.status == "applied" and job.applied_at is None:
                from datetime import datetime, timezone
                job.applied_at = datetime.now(timezone.utc)
        else:
            kind, applied = "suggestion", False
            why = "a backward move" if not allowed(current, args.status) else f"confidence {args.confidence:.2f}"
            text = f"Suggested: {current} -> {args.status} ({why}; not applied). {args.note}"
        s.add(Event(job_id=job.id, kind=kind, author="agent", text=text, email_id=msg.id,
                    data={"from": current, "to": args.status, "quote": args.evidence_quote,
                          "confidence": args.confidence, "subject": msg.subject, "sender": msg.sender,
                          "run_id": state.run_id}))
        s.commit()
    state.artifacts.setdefault("email_results", {})[msg.id] = {
        "job_id": args.job_id, "category": args.status, "confidence": args.confidence, "applied": applied}
    return {"job_id": args.job_id, "applied": applied, "logged_as": kind, "status_now": args.status if applied else current}


def update_requires(state: RunState, args: UpdateArgs) -> str | None:
    matched = state.artifacts.get("candidates", {}).get(args.email_id)
    if matched is None:
        return f"call find_application with email_id='{args.email_id}' first."
    if args.job_id not in matched:
        return (f"job {args.job_id} was not among the applications matched to this email "
                f"({sorted(matched) or 'none'}). Only update a matched application.")
    if args.email_id in state.artifacts.get("email_results", {}):
        return "this email was already used for an update."
    return None


LIST = Tool(name="list_new_emails",
            description="Fetch emails received since the last refresh that may be about job applications "
                        "(pre-filtered by code). Returns id, sender, subject, date and snippet for each.",
            run=list_run)
FIND = Tool(name="find_application",
            description="Rank the open applications this email may be about (sender domain, company and role "
                        "named), and show the email text.",
            run=find_run, args=FindArgs,
            requires=lambda state, _a: None if state.calls.get("list_new_emails") else "call list_new_emails first.")
UPDATE = Tool(name="update_status",
              description="Record what an email means for one matched application: change its status (applied, "
                          "assessment, interview, offer, rejected, withdrawn, no_response) with a quote from the email. "
                          "Backward moves and low confidence are logged as suggestions instead.",
              run=update_run, args=UpdateArgs, requires=update_requires)
