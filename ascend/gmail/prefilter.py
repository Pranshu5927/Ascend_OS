"""Decide in code which emails might be about a job application, before any model sees them."""

import re

from ascend.gmail.client import Message

ATS_DOMAINS = ("greenhouse.io", "greenhouse-mail.io", "lever.co", "hire.lever.co", "myworkday.com",
               "myworkdayjobs.com", "smartrecruiters.com", "ashbyhq.com", "icims.com", "successfactors.com",
               "successfactors.eu", "taleo.net", "jobvite.com", "workablemail.com", "workable.com",
               "bamboohr.com", "recruitee.com", "teamtailor.com", "eightfold.ai", "oraclecloud.com")
JOB_WORDS = re.compile(r"\b(application|applied|applying|interview|assessment|coding challenge|hackerrank|codility|"
                       r"offer|unfortunately|regret|not (?:be )?moving forward|next steps|candidacy|recruit\w*|"
                       r"hiring|position|role)\b", re.I)
NOISE = re.compile(r"\b(newsletter|unsubscribe from job alerts|job alert|jobs you may like|recommended jobs)\b", re.I)


def company_tokens(companies: list[str]) -> set[str]:
    """'GoTo Group' -> {'goto'}: words long enough to identify a company in a domain or subject."""
    stop = {"group", "inc", "ltd", "limited", "pte", "the", "and", "company", "technologies", "labs", "co"}
    out = set()
    for c in companies:
        for w in re.findall(r"[a-z0-9]+", (c or "").lower()):
            if len(w) >= 3 and w not in stop:
                out.add(w)
    return out


def relevant(msg: Message, tokens: set[str]) -> str | None:
    """Why this email may matter, or None to ignore it."""
    domain = msg.sender_domain
    if any(domain == d or domain.endswith("." + d) for d in ATS_DOMAINS):
        return "ats_sender"
    text = f"{msg.subject} {msg.snippet}"
    if NOISE.search(text):
        return None
    if any(t in domain for t in tokens):
        return "company_sender"
    if JOB_WORDS.search(msg.subject) and any(t in text.lower() for t in tokens):
        return "company_named"
    if re.search(r"\b(interview|assessment|offer|unfortunately|your application)\b", msg.subject, re.I):
        return "job_words"
    return None
