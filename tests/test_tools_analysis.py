from pathlib import Path

import pytest

from ascend.db.models import Analysis
from ascend.db.session import session
from ascend.grading import grade
from ascend.llm.client import LLMError
from ascend.profile import load_goals
from ascend.tools.goal_fit import TOOL as GOAL_FIT
from ascend.tools.rate_profile import TOOL as RATE
from ascend.tools.registry import Registry
from ascend.tools.scrape_job import JobPosting
from tests.fakes import fake_llm

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = Registry([RATE, GOAL_FIT])
GRADERS = ["grader-a", "grader-b", "grader-c"]


def a_grade(overall, fixes=("Quantify impact",)):
    c = {"score": int(overall), "reason": "x"}
    return {"requirement_coverage": c, "evidence_strength": c, "relevance": c, "seniority_fit": c,
            "impact_clarity": c, "overall": overall, "top_fixes": list(fixes), "summary": "s"}


def by_model(table):
    """One reply function for every call, answering by model, so thread order does not matter."""
    def reply(model, messages):
        return table[model]
    return reply


def with_job(state):
    state.artifacts["job"] = JobPosting(company="Acme Pay", role="Data Scientist", city="Singapore",
                                        country="Singapore", must_have=["Python", "Churn modelling"],
                                        summary="Payments DS.")
    state.artifacts["jd_text"] = "We need a data scientist."
    state.calls.update({"scrape_job": 1, "match_skills": 1})
    state.settings = state.settings.model_copy(update={"grader_models": GRADERS})
    return state


def test_panel_median_spread_and_fix_order():
    reply = by_model({"grader-a": a_grade(6.0, ["A1", "A2"]), "grader-b": a_grade(7.5, ["B1"]),
                      "grader-c": a_grade(9.0, ["A1", "C2"])})
    llm, _ = fake_llm(*[reply] * 3)
    panel = grade(llm, GRADERS, "profile", "doc", "job", "test")
    assert panel.median == 7.5 and panel.spread == 3.0 and panel.disagree
    assert panel.fixes() == ["A1", "B1", "A2", "C2"]


def test_panel_survives_one_failed_grader_but_not_all():
    reply = by_model({"grader-a": a_grade(6.0), "grader-b": "not json", "grader-c": a_grade(8.0)})
    llm, _ = fake_llm(*[reply] * 4)  # b is asked twice (one retry)
    panel = grade(llm, GRADERS, "resume", "doc", "job", "test")
    assert panel.median == 7.0 and [f["model"] for f in panel.failed] == ["grader-b"]

    llm, _ = fake_llm(*["nope"] * 6)
    with pytest.raises(LLMError, match="every grader failed"):
        grade(llm, GRADERS, "resume", "doc", "job", "test")


def test_rate_profile_needs_matching_first_then_saves(make_state):
    state, _ = make_state()
    state.calls["scrape_job"] = 1
    assert "call match_skills first" in REGISTRY.execute("rate_profile", {}, state).result["error"]

    reply = by_model({m: a_grade(s) for m, s in zip(GRADERS, (6.0, 7.0, 8.0))})
    state, transport = make_state(*[reply] * 3)
    out = REGISTRY.execute("rate_profile", {}, with_job(state))
    assert out.ok and out.result["profile_rating"]["median"] == 7.0
    system = transport.requests[0]["messages"][0]["content"]
    assert "FULL experience repository" in system and "Most real applicants score 4-7" in system
    with session() as s:
        assert s.query(Analysis).filter_by(job_id=state.job_id).one().profile_median == 7.0


GOALS = load_goals(ROOT / "data" / "goals.example.json")


def fit(**overrides):
    base = {"score": 8, "role_rank": 1, "location": "primary", "company_tier": "priority",
            "aligned": [{"goal": "Data Scientist", "evidence": "Title matches"}],
            "conflicts": [], "deal_breakers_hit": [], "unknowns": ["visa"], "summary": "Good fit."}
    return base | overrides


def test_goal_fit_rejects_invented_goals(make_state):
    invented = fit(aligned=[{"goal": "Become a CTO within a year", "evidence": "x"}])
    state, transport = make_state(invented, fit())
    state = with_job(state)
    state.artifacts["goals"] = GOALS
    out = REGISTRY.execute("goal_fit", {}, state)
    assert out.ok and out.result["goal_fit_score"] == 8
    assert "must be copied word for word" in transport.requests[1]["messages"][-1]["content"]


def test_deal_breaker_caps_the_score_in_code(make_state):
    hit = fit(score=8, deal_breakers_hit=[{"deal_breaker": "Pure reporting or dashboard-only roles",
                                           "evidence": "Role is maintaining dashboards"}])
    state, _ = make_state(hit)
    state = with_job(state)
    state.artifacts["goals"] = GOALS
    out = REGISTRY.execute("goal_fit", {}, state)
    assert out.result["goal_fit_score"] == 3 and out.result["capped_by_deal_breaker"]
    with session() as s:
        saved = s.query(Analysis).filter_by(job_id=state.job_id).one().goal_fit
        assert saved["score"] == 3 and saved["model_score"] == 8
