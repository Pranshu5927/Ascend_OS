# Ascend OS: spec

**The operating system for your career.** Keep one verified record of your work, and use it to find roles, tailor resumes, track applications and prepare for interviews.

Status: v2, 2026-12-25 (v1 archived in archive/SPEC-v1.md). Build plan: [PLAN.md](PLAN.md)

## Principles

1. **Evidence first.** Every claim the system writes traces to an entry in the career repository. It may rephrase, never invent.
2. **The user approves.** Nothing is sent, submitted or scheduled without explicit approval.
3. **Private by default.** Profiles, resumes and keys never enter git.
4. **Multi-user data model, single-user product.** Every record has an owner from day one. Accounts, billing and hosting wait until it works well for one person.

## Milestone 1: application dashboard with a tailoring agent (EAG Assignment 3)

**Paste a company job URL; an agent builds a verified one-page resume and a dashboard card. Gmail keeps each application's status current.**

| Step | What happens |
|---|---|
| 1. Intake | Scrape the posting (or take pasted text) and extract company, role, city, salary and requirements |
| 2. Analyze | Match requirements to evidence; rate the profile (3 GPT graders); rate fit with career goals; research market salary with sources |
| 3. Tailor | Write resume content citing experience IDs; code fills in every fact |
| 4. Verify | Code checks numbers, tools and IDs; an LLM checks for overstated claims and grammar; failures go back to step 3 |
| 5. Render | LaTeX to PDF, then check: one page, nothing broken; failures go back to step 3 |
| 6. Grade | 3 GPT graders score the resume; best = validated, highest median, and median >= profile rating - 0.5 |
| 7. Save | Card, analysis, salary, every resume version and the full agent trace |
| 8. Track | You apply manually; Refresh reads new Gmail messages and updates statuses through the comment log |

The model chooses the order of steps; code refuses any step whose prerequisites are not met.

**Done when:**

- No unsupported numbers or tools in any accepted resume (automated check), and no invented claims (manual review)
- Every accepted resume compiles and fits on one page
- Fit score falls in the labelled range for at least 8 of 10 JDs in `data/eval/jd_fit.json`
- A refresh updates the right application for test rejection and interview emails
- Cost and latency are recorded for every run

**Not in this milestone:** job discovery, cover letters, interview prep, accounts, hosting.

## Proposed stack

| Part | Choice | Why |
|---|---|---|
| Backend | Python, FastAPI | Does every LLM call; suits email sync and scheduled jobs |
| Database | SQLite through SQLAlchemy | No setup now; can move to Postgres for hosting |
| Models | OpenAI GPT (orchestrator, writer, 3 graders) | One provider keeps A3 simple; the client allows adding others later |
| PDF | LaTeX | Keeps the existing resume format |
| UI | Next.js dashboard | Cards, detail pages and a live agent trace; never calls an LLM |
| Search, email | Tavily, Gmail API (read-only) | Salary research; application status updates |

## Core data

Every table carries a `user_id`.

- **Experience:** problem, work done, tech, impact, dates
- **Job:** original JD text, company, role, source link
- **Analysis:** fit score, matches, gaps, model, cost
- **Resume version:** bullets with experience IDs, PDF, linked job

## Later milestones

2. Calendar sync
3. Job discovery from job APIs and company career pages
4. Interview preparation
5. Accounts, per-user cost limits and hosting

## Open decisions

1. Base LaTeX template: the External resume is assumed, pending confirmation.
2. Which profile entries need more detail or stronger metrics?
