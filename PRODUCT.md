# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
One job seeker (the owner), a data scientist at JPMorganChase looking for Data Scientist / Decision Scientist
roles in Singapore and India. Used at a desk on a laptop browser during a job search: add a posting, read
the agent's verdict, download the tailored resume, apply manually, refresh email for status changes.
Secondary viewers: EAG course graders and the A3 demo video audience (confirmed 2026-12-25).
Later the product may be hosted for other job seekers; not a design target yet.

## Product Purpose
A job-application dashboard backed by an AI agent. Each card is one posting: fit rating, career-goal fit,
market salary with sources, a verified one-page resume, a status and a comment log. Success: the owner
applies to the right roles with resumes that contain no invented claims, and never loses track of an
application.

## Positioning
Evidence first: every resume claim traces to an entry in the owner's career repository and is checked by
code before it is rendered; salary figures must quote their sources; every agent step is visible and
saved. Scores are explained (formula, three graders, spread), not asserted.

## Operating Context
- The agent runs for about a minute per job; its trace (thoughts, tool calls, results, refusals) streams live.
- Statuses: processing, drafted, needs_review, applied, assessment, interview, offer, rejected, withdrawn,
  no_response, failed.
- Recommendation bands: strong yes (8+), worth applying (6.5-8), maybe (5-6.5), skip (<5).
- Refresh reads Gmail (read-only) and writes status changes or suggestions into each job's comment log.
- Backend: FastAPI at localhost:8000; the browser never calls an LLM or sees a key.

## Capabilities and Constraints
- Next.js (App Router, TypeScript, Tailwind) in web/; types generated from the API's OpenAPI schema.
- Desktop-first, mobile usable (confirmed). Single user, no accounts.
- Real data only: never show invented jobs, scores or salaries outside empty states.

## Evidence on Hand
- Real cards in storage/ascend.db (e.g. GoTo Group, Senior Data Scientist).
- Resume PDFs and PNG previews per version under storage/resumes/.

## Product Principles
1. The evidence is the hero: scores always come with their reasons, sources and graders.
2. Calm, precise instrument (confirmed tone): quiet, dense, trustworthy; little decoration.
3. Show the agent's work: refusals and recoveries are visible, not hidden.
4. The user decides: nothing is sent or submitted; suggestions are marked as suggestions.
