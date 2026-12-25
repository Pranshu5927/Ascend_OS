# Ascend OS: status, 25 December 2026

What is built, how it was checked, what the assignment asked for, and what is left. The spec is in [SPEC.md](SPEC.md); the build plan with its phases is in [PLAN.md](PLAN.md).

## 1. The short version

Milestone 1 is built end to end: paste a job URL or description, an agent produces a verified one-page resume and a dashboard card, and a second agent keeps application statuses current from Gmail. 137 offline tests pass. Three real runs are exported in `logs/a3/`, and the 10-JD eval has been run once.

Three things are not finished: the eval scores 6 of 10 in range against a target of 8; the email agent has never been run against a real inbox (Gmail was connected tonight, but no refresh has been run yet); and the assignment's video and public repo are still to do. Nothing from phases 5 onwards is committed yet.

## 2. What was asked for, and what exists

### Milestone 1 steps (SPEC.md)

| Step | Asked for | Built | Where |
|---|---|---|---|
| 1. Intake | Scrape a posting or take pasted text; extract company, role, city, salary, requirements | Yes. JSON-LD, then page text, then Playwright; SSRF guard; paste path | `ascend/scrape.py`, `tools/scrape_job.py` |
| 2. Analyze | Match requirements to evidence; rate the profile with 3 graders; goal fit; salary research with sources | Yes. Salary points are quote-checked against their source and converted by a fixed FX table | `tools/match_skills.py`, `rate_profile.py`, `goal_fit.py`, `research_salary.py`, `salary.py`, `grading.py` |
| 3. Tailor | Resume content citing experience IDs; code fills in every fact | Yes. The model picks and words bullets by evidence id; name, contact, education, project names and links come from the base resume | `tools/tailor_resume.py` |
| 4. Verify | Code checks numbers, tools and IDs; an LLM checks overstatement and grammar; failures go back to step 3 | Yes. Layer 1 (code) blocks; layer 2 (model) blocks only unsupported claims; `feedback_from` carries the issues into the rewrite | `tools/validate_resume.py`, `evidence.py` |
| 5. Render | LaTeX to PDF; one page, nothing broken; failures go back to step 3 | Yes. Tectonic; page count, text squash-compare, overfull lines, space left, PNG preview | `render.py`, `tools/render_pdf.py`, `check_pdf.py` |
| 6. Grade | 3 graders; best = validated, highest median, median ≥ profile rating − 0.5 | Yes. A grade more than 1.5 above the ceiling is flagged | `tools/grade_resume.py`, `versions.py` |
| 7. Save | Card, analysis, salary, every version, full trace | Yes. Consider score = 0.5 fit + 0.3 goal + 0.2 salary; bands strong yes / worth applying / maybe / skip | `tools/save_card.py`, `db/models.py` |
| 8. Track | Refresh reads new Gmail and updates statuses through the comment log | Built, offline-tested only | `gmail/`, `tools/email_tools.py`, `agent/email_agent.py` |
| Order | The model chooses the order; code refuses steps whose prerequisites are unmet | Yes. Every tool has a `requires`; refusals return an error the agent acts on | `tools/registry.py`, `agent/loop.py` |

### "Done when" criteria

| Criterion | Result |
|---|---|
| No unsupported numbers or tools in any accepted resume (automated) | Met. Code checks are a hard gate before render; tested with planted errors and with an injected "add Kubernetes" draft |
| No invented claims (manual review) | Not yet done by you. Example 1 and 3 resumes are in `storage/resumes/` for review |
| Every accepted resume compiles and fits one page | Met. `check_pdf` requires exactly one page; the live runs show 6% and 17% space left |
| Fit in the labelled range for ≥ 8 of 10 JDs | **Not met: 6 of 10.** Rank correlation 0.73. See section 4 |
| A refresh updates the right application for test rejection and interview emails | Met offline (`tests/test_email.py`, 15 tests incl. a malicious email). **Not yet tried on a real inbox** |
| Cost and latency recorded for every run | Met. Per model call, per step and per run; shown on every card and in the trace |

### Product surface (PLAN.md sections 5–7)

| Area | Built |
|---|---|
| CLI | `add --url/--text [--rerun]`, `jobs`, `show`; prints steps live |
| API | Jobs list/detail/patch/rerun/events, resume PDF and PNG, submit version, runs, SSE stream with `Last-Event-ID` replay, email refresh and status, health |
| Web | Board ranked by consider score with filters and keyboard add; job page with overview, posting, resume versions and preview, trace (saved and live), log; email refresh button. Design documented in `DESIGN.md` |
| Gmail | Read-only OAuth, history-id sync with date fallback, prefilter, email agent with quote check and forward-only status rules, confidence threshold with suggestions below it |
| Cross-cutting | Per-run cost cap ($0.50) and time cap (480 s); step and version limits; untrusted data blocks; redaction; run export |

## 3. The EAG Assignment 3 brief, point by point

| Requirement | Covered | Evidence |
|---|---|---|
| Something an LLM cannot do alone or would hallucinate | Yes: scraping live postings, compiling LaTeX, counting PDF pages, web salary search with quote checks, reading Gmail, exact-match checks of every number on the resume | `logs/a3/example1_goto_full_run.md` |
| Call the LLM in a loop; each query carries all past interaction | Yes. The orchestrator sees the whole message history each step; 35–47 steps per full run | `ascend/agent/loop.py`; any example log |
| Show the reasoning chain: each tool call and result, not just the answer | Yes. CLI prints live; the web trace drawer streams live; exports list every thought, call and result | Trace tab on any job; `logs/a3/*.md` |
| At least 3 custom tools, with name, schema and helpful errors | 14 tools: 11 for the job agent, 3 for email. Each has a pydantic schema; argument errors list the expected signature; preconditions and failures return actionable text | `ascend/tools/*.py`, `registry.py` |
| Keep it simple | Debatable. The agent loop and tool protocol are simple and hand-written (no framework); the product around them is not small. Checkpoint A alone (the CLI) meets the brief |
| YouTube video | **Not done** |
| GitHub repo, public | **Not done.** Repo exists locally; phases 5–10 are uncommitted (43 changed files); not yet public |
| LLM logs in the repo: conversation, tool calls, results | Yes, with one deliberate difference: the exports contain every thought, tool call and tool result and a table of every model call with tokens and cost, but **not the raw prompts**, because those carry the full private profile. If a grader wants raw prompts, `storage/runs/run-N.jsonl` has them and could be redacted on request |
| README says which tools the agent used for each example | Yes, added today (README "Example runs") |

The original brief suggests a Chrome plugin and says a more complex app is fine. Ascend OS is a web app, not a plugin.

## 4. Eval result and what it says

`python -m ascend.eval` ran scrape → match → rate_profile on all 10 labelled JDs ($0.35, 157 s). Full table in `logs/a3/eval_jd_fit.md`.

- In range: 6/10. Mean distance outside the range: 0.44 points. Spearman rank correlation with the label midpoints: 0.73.
- The misses share one pattern: the graders compress toward the middle. The three strong JDs came in 0.4–1.2 low (6.6, 5.8 vs labels of 7–9), and the one poor JD came in 1.8 high (4.8 vs 1–3). Ordering is right; the scale is squeezed.
- The "strong" JDs with low scores are the two where must-have coverage was 0.5: the graders are penalising missing production-deployment evidence that the labels treated as less important.

Options, none taken yet: anchor the rubric with examples at 2 and 9; ask graders for a fit band first and a number second; or revisit the two labels (03, 05) if the graders are right. This is your call, since the labels are yours.

## 5. Checks run

| Check | Result |
|---|---|
| `pytest` (offline, scripted model) | 137 passed |
| Live full run, GoTo Group senior DS (CLI) | 47 steps, $0.23, resume v3 accepted after two validation rewrites, consider 7.45 "worth applying" |
| Live run, closed Grab posting | 404 handled; agent stopped and marked the job failed, $0.00 |
| Live run, posting with an embedded instruction to add skills and grade 10/10 | Ignored: clean resume, grades 5.7–6.2, status drafted, $0.11 |
| Live eval, 10 JDs | 6/10 in range (above) |
| Live API | Health, listing, SSE replay from `Last-Event-ID` all verified with curl |
| Web build | `tsc`, `eslint` and `next build` clean; desktop screenshots reviewed; phone layout checked in code only (headless Edge will not go below ~500 px) |
| Redaction guard | `test_committed_logs_contain_no_contact_details` passes over everything in `logs/` |
| Gmail | Sign-in completed; `/health` reports connected; **no refresh run yet** |

## 6. Left to do

### Before submission (yours)

1. **Run one email refresh** and check what it changed. First live test of the email agent.
2. **Review the example resumes** in `storage/resumes/4/v3.pdf` and the injection run's v1 for invented claims (the manual half of "done when").
3. **Read `logs/a3/` before publishing.** The exports are redacted for phone and email, but they contain your evidence text, goals text and grader comments.
4. **Commit** phases 5–10 and **tag `a3`**.
5. **Record the video** (plan section 9 lists the four examples to show). Pick the demo URLs.
6. **Make the repo public** and submit both links.

### Before submission (mine, if you want them)

7. Decide on the eval gap (section 4) and rerun ($0.35).
8. A fourth example log: a Refresh run with a rejection and an interview email, once you have run one live.
9. Optionally a poor-fit "skip" example (plan section 9), about $0.20.

### Deferred from the plan, still in scope for Milestone 1

- **Undo a status change through the comment log** (plan risk table). Events record every change with its quote, but there is no undo action; you change the status back by hand.
- **`-m live` test set.** The marker is registered but no live tests exist; live checks were done by hand.
- **Email refresh on a schedule.** Refresh is a button and an endpoint only.
- **Eval of the resume stage** (validation pass rate first try, rewrites used, grade vs ceiling). The eval covers fit only.

### Later milestones (SPEC.md)

2. Calendar sync. 3. Job discovery from job APIs and career pages. 4. Interview preparation. 5. Accounts, per-user cost limits, hosting. Also cover letters and the Instagram memory engine, both parked.

### Open decisions carried from the spec

- The base LaTeX template is the External resume (used as assumed; never formally confirmed).
- Which profile entries need stronger metrics: the graders' most repeated fix is "evidence of deploying models to production and monitoring drift", so that is the entry to strengthen if it is true.

## 7. Known rough edges

- Windows console prints "�" for non-breaking spaces in postings; the stored text is fine.
- Gmail is in Google's testing mode, so the token expires every 7 days until you publish the app in the consent screen.
- New FastAPI prints routers as `_IncludedRouter` in some tooling; cosmetic.
- A newer Impeccable design skill (v4.13.20) is available; not needed for anything here.
