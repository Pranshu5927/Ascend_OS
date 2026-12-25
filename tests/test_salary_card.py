import pytest

from ascend import salary
from ascend.db.models import Event, Job, ResumeVersion, SalaryEstimate
from ascend.db.session import session
from ascend.grading import PanelResult
from ascend.profile import SalaryExpectation
from ascend.salary import Source
from ascend.tools import research_salary
from ascend.tools.registry import Registry
from ascend.tools.save_card import TOOL as SAVE, band, consider, posted_annual, salary_score
from ascend.tools.scrape_job import JobPosting

REGISTRY = Registry([research_salary.TOOL, SAVE])

PAGE = ("Data Scientist salaries at Acme Pay in Singapore: the average is S$7,500 per month, "
        "ranging from S$6,000 to S$9,000. Senior Data Scientists earn $150k a year.")
SOURCES = [Source("https://pay.example/acme", "Acme Pay salaries", PAGE),
           Source("https://jobs.example/ds", "DS salaries SG", "Typical data scientist pay is SGD 96,000 a year.")]


def point(**kw):
    base = {"source_url": "https://pay.example/acme", "quote": "the average is S$7,500 per month",
            "amount_min": 7500, "currency": "SGD", "period": "month", "relevance": "this_company_and_role"}
    return base | kw


@pytest.mark.parametrize("text, want", [
    ("$120k", [120000]), ("S$5,000", [5000]), ("12 LPA", [1200000]), ("1.5 crore", [15000000]),
    ("5 months", [5]), ("12 locations", [12]),
])
def test_amounts(text, want):
    assert salary.amounts(text) == want


def test_stats_need_three_points_for_mean_and_median():
    assert salary.summarise([1, 2]).median is None and salary.summarise([1, 2]).confidence == "low"
    s = salary.summarise([90_000, 96_000, 108_000])
    assert (s.min, s.max, s.median, s.mean, s.confidence) == (90_000, 108_000, 96_000, 98_000, "medium")


def with_job(state):
    state.artifacts["job"] = JobPosting(company="Acme Pay", role="Data Scientist", city="Singapore",
                                        country="Singapore", must_have=["Python"], summary="DS.")
    state.calls["scrape_job"] = 1
    state.settings = state.settings.model_copy(update={"tavily_api_key": "test-key"})
    return state


def test_salary_keeps_only_quoted_points_and_converts(make_state, monkeypatch):
    monkeypatch.setattr(salary, "tavily_search", lambda q, key: SOURCES)
    points = [
        point(),                                                              # kept: 90,000/yr
        point(quote="ranging from S$6,000 to S$9,000", amount_min=6000, amount_max=9000),  # kept: 90,000
        point(source_url="https://jobs.example/ds", quote="SGD 96,000 a year", amount_min=96000,
              period="year", relevance="this_role_elsewhere"),                 # kept
        point(quote="the average is S$8,500 per month", amount_min=8500),      # invented quote
        point(quote="the average is S$7,500 per month", amount_min=9500),      # amount not in quote
        point(quote="Senior Data Scientists earn $150k a year", amount_min=150000, currency="USD",
              period="year", relevance="other"),                               # different role
        point(source_url="https://made.up/x"),                                 # unknown source
    ]
    state, transport = make_state({"points": points})
    out = REGISTRY.execute("research_salary", {}, with_job(state))
    assert out.ok, out.result
    r = out.result
    assert (r["currency"], r["n_points"], r["min"], r["max"], r["median"]) == ("SGD", 3, 90000, 96000, 90000)
    assert r["rejected_points"] == 4
    assert {x["reason"] for x in r["rejected_examples"]} >= {"quote not in source", "amount not in quote"}
    assert '<untrusted source="search result 1">' in transport.requests[0]["messages"][-1]["content"]
    with session() as s:
        assert s.query(SalaryEstimate).filter_by(job_id=state.job_id).one().n_points == 3


def test_salary_without_key_or_results_is_a_soft_failure(make_state, monkeypatch):
    state, _ = make_state()
    with_job(state).settings = state.settings.model_copy(update={"tavily_api_key": ""})
    assert "Continue without it" in REGISTRY.execute("research_salary", {}, state).result["error"]
    monkeypatch.setattr(salary, "tavily_search", lambda q, key: [])
    state, _ = make_state()
    assert "Continue without salary data" in REGISTRY.execute("research_salary", {}, with_job(state)).result["error"]


EXP = SalaryExpectation(market="Singapore", currency="SGD", floor_annual=80_000, target_min_annual=100_000,
                        target_max_annual=140_000)


@pytest.mark.parametrize("value, want", [(40_000, 2.5), (80_000, 4.0), (90_000, 5.5), (100_000, 7.0),
                                         (120_000, 8.5), (200_000, 10.0), (None, None)])
def test_salary_score(value, want):
    assert salary_score(value, EXP) == want


def test_posted_salary_and_consider_formula():
    assert posted_annual("SGD 7,000 - 9,000 a month") == 96_000
    assert posted_annual("USD 120k-140k") == 130_000
    assert posted_annual("Competitive") is None
    assert consider(8.0, 7.0, 6.0) == (7.3, [])
    assert consider(8.0, None, None) == (6.5, ["no_goal_fit_score", "no_salary_score"])
    assert [band(x) for x in (8.0, 7.9, 6.5, 5.0, 4.9)] == ["strong yes", "worth applying", "worth applying",
                                                            "maybe", "skip"]


def test_save_card_preconditions_then_saves(make_state):
    state, _ = make_state({"summary": "Worth applying: strong SQL and Python fit."})
    with_job(state)
    out = REGISTRY.execute("save_card", {}, state)
    assert out.kind == "refused" and "rate_profile, goal_fit, research_salary" in out.result["error"]
    state.attempts.update({"rate_profile": 1, "goal_fit": 1, "research_salary": 1})  # salary failed: fine
    assert "no resume version has been graded" in REGISTRY.execute("save_card", {}, state).result["error"]

    state.artifacts["profile_rating"] = PanelResult(grades=[], median=8.0, spread=0.5)
    state.artifacts["goal_fit"] = {"score": 7, "summary": "Aligned.", "deal_breakers_hit": []}
    state.artifacts["goals"] = None
    with session() as s:
        s.add(ResumeVersion(job_id=state.job_id, version=1, resume={}))
        s.commit()
    state.versions[1] = {"validation": {"passed": True, "issues": []}, "check": {"passed": True},
                         "grades": PanelResult(grades=[], median=7.8)}
    out = REGISTRY.execute("save_card", {}, state)
    assert out.ok, out.result
    assert out.result["consider_score"] == 7.1 and out.result["recommendation"] == "worth applying"
    assert out.result["best_resume"] == 1 and out.result["resume_accepted"]
    assert out.result["flags"] == ["no_salary_score"]
    with session() as s:
        job = s.get(Job, state.job_id)
        assert job.status == "drafted" and job.summary.startswith("Worth applying")
        assert s.query(ResumeVersion).filter_by(job_id=state.job_id, version=1).one().is_best
        assert "Card saved: worth applying" in s.query(Event).filter_by(job_id=state.job_id).one().text
