# Ascend OS: spec

**The operating system for your career.** Keep one verified record of your work, and use it to find roles, tailor resumes, track applications and prepare for interviews.

Status: draft for review, 2026-12-20

## Principles

1. **Evidence first.** Every claim the system writes traces to an entry in the career repository. It may rephrase, never invent.
2. **The user approves.** Nothing is sent, submitted or scheduled without explicit approval.
3. **Private by default.** Profiles, resumes and keys never enter git.
4. **Multi-user data model, single-user product.** Every record has an owner from day one. Accounts, billing and hosting wait until it works well for one person.

## Milestone 1: tailored resume

**Paste a JD, get a one-page PDF resume with every bullet traceable to evidence.**

| Step | What happens |
|---|---|
| 1. Analyze | Compare the JD with the profile: fit score, matched and missing skills, relevant experience IDs (ported from Assignment 2) |
| 2. Select | Choose the experiences that best support this JD |
| 3. Rewrite | Tailor the bullets; each cites at least one experience ID |
| 4. Verify | Reject any bullet with a number, tool or claim not found in its cited experience; retry once with the errors, then fall back to the original wording |
| 5. Render | Fill the LaTeX template and compile a one-page PDF |
| 6. Save | Store the JD, analysis, resume version and evidence links together |

**Done when**, across the 10 JDs in `data/eval/jd_fit.json`:

- No unsupported numbers or tools in any generated bullet (automated check), and no invented claims (manual review)
- Every resume compiles and fits on one page
- Fit score falls in the labelled range for at least 8 of 10 JDs (Assignment 2 best: 7 of 10)
- Cost and latency are recorded for every run

**Not in this milestone:** job discovery, email, tracking dashboard, cover letters, accounts, hosting.

## Proposed stack

| Part | Choice | Why |
|---|---|---|
| Backend | Python, FastAPI | Suits later email sync and scheduled jobs |
| Database | SQLite through SQLAlchemy | No setup now; can move to Postgres for hosting |
| Models | Gemini and OpenAI behind one interface | Already compared in Assignment 2 |
| PDF | LaTeX | Keeps the existing resume format |
| UI | Simple server-rendered pages | Enough to test the workflow |

## Core data

Every table carries a `user_id`.

- **Experience:** problem, work done, tech, impact, dates
- **Job:** original JD text, company, role, source link
- **Analysis:** fit score, matches, gaps, model, cost
- **Resume version:** bullets with experience IDs, PDF, linked job

## Later milestones

2. Application tracker
3. Email and calendar sync
4. Job discovery from job APIs and company career pages
5. Interview preparation
6. Accounts, per-user cost limits and hosting

## Open decisions

1. Base LaTeX template: the External resume is assumed, pending confirmation.
2. Which profile entries need more detail or stronger metrics?
