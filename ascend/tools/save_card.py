"""Tool: finish a job: choose the best resume, compute the consider score, write the card.

Choice and score are code; one model call writes the 2-3 sentence summary from stored results.
The same code saves a partial card when a run is stopped by a limit (without the model call).
"""

import re

from pydantic import BaseModel, Field

from ascend import salary
from ascend.agent.state import RunState
from ascend.db.models import Event, Job, ResumeVersion, Status
from ascend.db.session import session
from ascend.profile import Goals, SalaryExpectation, load_goals
from ascend.tools import versions
from ascend.tools.registry import Tool

WEIGHTS = {"fit": 0.5, "goal_fit": 0.3, "salary": 0.2}
NEUTRAL = 5.0  # used for a missing part, and flagged
BANDS = [(8.0, "strong yes"), (6.5, "worth applying"), (5.0, "maybe"), (0.0, "skip")]
FORMULA = "0.5 x fit + 0.3 x goal fit + 0.2 x salary score"


def posted_annual(text: str | None) -> float | None:
    """'SGD 7,000 - 9,000 a month' -> 96000.0 (midpoint, annual)."""
    if not text:
        return None
    values = [v for v in salary.amounts(text) if v >= 100]
    if not values:
        return None
    low = text.lower()
    period = ("hour" if re.search(r"hour|/hr|per hr", low) else
              "month" if re.search(r"month|/mo\b|p\.m\.|monthly", low) else "year")
    return salary.annual((min(values) + max(values)) / 2, period)


def salary_score(value: float | None, exp: SalaryExpectation | None) -> float | None:
    """1-10: under the floor scores 1-4, floor to target 4-7, within the target range 7-10."""
    if value is None or exp is None:
        return None
    floor, tmin, tmax = exp.floor_annual, exp.target_min_annual, exp.target_max_annual
    if value < floor:
        return round(1 + 3 * value / floor, 1)
    if value < tmin:
        return round(4 + 3 * (value - floor) / (tmin - floor), 1) if tmin > floor else 7.0
    if tmax is None:
        return 8.5
    if value >= tmax:
        return 10.0
    return round(7 + 3 * (value - tmin) / (tmax - tmin), 1)


def band(score: float) -> str:
    return next(name for floor, name in BANDS if score >= floor)


def consider(fit: float | None, goal: float | None, sal: float | None) -> tuple[float, list[str]]:
    parts, flags = {"fit": fit, "goal_fit": goal, "salary": sal}, []
    for name, value in parts.items():
        if value is None:
            flags.append(f"no_{name}_score")
    score = sum(WEIGHTS[k] * (v if v is not None else NEUTRAL) for k, v in parts.items())
    return round(score, 2), flags


class Summary(BaseModel):
    summary: str = Field(description="2-3 sentences for the candidate: should they apply, and why")


SYSTEM = """You write the summary on a job card for a candidate, from analysis results you are given.
Two or three plain sentences: the recommendation, the main reasons (fit, goals, salary), and the biggest
gap or risk. Use only the facts given; no new numbers."""


def _goals(state: RunState) -> Goals | None:
    if "goals" not in state.artifacts:
        try:
            state.artifacts["goals"] = load_goals()
        except FileNotFoundError:
            state.artifacts["goals"] = None
    return state.artifacts["goals"]


def finalize(state: RunState, status: str, stop_reason: str | None = None, write_summary: bool = True) -> dict:
    rating = state.artifacts.get("profile_rating")
    fit = rating.median if rating else None
    goal = (state.artifacts.get("goal_fit") or {}).get("score")
    sal = state.artifacts.get("salary") or {}
    posting = state.artifacts.get("job")

    currency = sal.get("currency") or (salary.currency_for(posting.country, posting.salary_posted) if posting else None)
    goals = _goals(state)
    exp = goals.salary_for(currency) if goals and currency else None
    posted = posted_annual(posting.salary_posted if posting else None)
    market = posted if posted is not None else (sal.get("median") or (
        (sal["min"] + sal["max"]) / 2 if sal.get("min") is not None else None))
    s_score = salary_score(market, exp)

    score, flags = consider(fit, goal, s_score)
    choice = versions.best_version(state.versions, fit, state.settings.ceiling_margin)
    flags += choice.flags
    if rating and rating.disagree:
        flags.append("graders_disagree")
    if sal and sal.get("confidence") == "low":
        flags.append("salary_low_confidence")
    if (state.artifacts.get("goal_fit") or {}).get("deal_breakers_hit"):
        flags.append("deal_breaker")
    if stop_reason:
        flags.append(f"stopped: {stop_reason}")
    recommendation = band(score)

    best = state.versions.get(choice.version) if choice.version else None
    resume_median = best["grades"].median if best and best.get("grades") else None
    facts = {
        "role": f"{posting.role} at {posting.company}" if posting else "unknown",
        "recommendation": recommendation, "consider_score": score,
        "profile_fit": fit, "resume_grade": resume_median, "goal_fit": goal,
        "goal_summary": (state.artifacts.get("goal_fit") or {}).get("summary"),
        "salary": {k: sal.get(k) for k in ("currency", "min", "max", "median", "confidence")} if sal else None,
        "salary_posted": posting.salary_posted if posting else None,
        "salary_score": s_score,
        "gaps": [m.requirement for m in (state.artifacts.get("match") or {}).get("matches", []) if m.status == "gap"][:5],
        "flags": flags,
    }
    if write_summary:
        text = state.llm.call_json(model=state.settings.utility_model, system=SYSTEM, schema=Summary,
                                   purpose="save_card:summary",
                                   messages=[{"role": "user", "content": str(facts)}]).data.summary
    else:
        text = (f"{recommendation.capitalize()} (score {score}). Run stopped early ({stop_reason}); "
                "review the card before applying.")

    with session() as s:
        job = s.get(Job, state.job_id)
        job.consider_score, job.recommendation, job.summary, job.flags = score, recommendation, text, flags
        job.status = status
        for row in s.query(ResumeVersion).filter_by(job_id=state.job_id):
            row.is_best = row.version == choice.version
        s.add(Event(job_id=state.job_id, kind="system", author="agent",
                    text=f"Card saved: {recommendation}, score {score}"
                         + (f", resume v{choice.version}" if choice.version else ", no resume")
                         + (f". Stopped: {stop_reason}" if stop_reason else "."),
                    data={"run_id": state.run_id, "flags": flags}))
        s.commit()
    state.artifacts["card"] = facts | {"summary": text, "best_version": choice.version}

    return {
        "recommendation": recommendation, "consider_score": score, "formula": FORMULA,
        "parts": {"fit": fit, "goal_fit": goal, "salary_score": s_score},
        "best_resume": choice.version, "resume_accepted": choice.accepted, "why": choice.reason,
        "flags": flags, "summary": text,
    }


def run(_args, state: RunState) -> dict:
    return finalize(state, Status.drafted)


def requires(state: RunState, _args) -> str | None:
    missing = [t for t in ("rate_profile", "goal_fit", "research_salary") if not state.attempts.get(t)]
    if missing:
        return f"call {', '.join(missing)} first (a failed attempt is enough)."
    graded = any(v.get("grades") for v in state.versions.values())
    at_limit = len(state.versions) >= state.settings.max_resume_versions
    if not (graded or at_limit):
        return ("no resume version has been graded yet. Finish the resume steps (tailor_resume, "
                "validate_resume, render_pdf, check_pdf, grade_resume) first.")
    return None


TOOL = Tool(
    name="save_card",
    description="Finish: choose the best resume version, compute the consider score (fit, goal fit, salary), "
                "write the card summary and save everything. Call last.",
    run=run, requires=requires,
)
