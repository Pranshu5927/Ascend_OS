import copy
import sqlite3

import pytest

from ascend.db.models import ResumeVersion
from ascend.db.session import init_db, session
from ascend.grading import PanelResult
from ascend.profile import Experience
from ascend.resume import Resume
from ascend.tools.check_pdf import TOOL as CHECK
from ascend.tools.grade_resume import TOOL as GRADE
from ascend.tools.registry import Registry
from ascend.tools.render_pdf import TOOL as RENDER
from ascend.tools.scrape_job import JobPosting
from ascend.tools.tailor_resume import TOOL as TAILOR, role_slots, start_key
from ascend.tools.validate_resume import TOOL as VALIDATE
from ascend.tools.versions import best_version
from tests.conftest import ROOT
from tests.test_tools_analysis import GRADERS, a_grade, by_model

REGISTRY = Registry([TAILOR, VALIDATE, RENDER, CHECK, GRADE])
BASE = Resume.model_validate_json((ROOT / "data" / "resume.example.json").read_text(encoding="utf-8"))
CLEAN = {"claims": [], "language": []}


def draft(**overrides):
    d = {
        "summary": "Data Scientist moving into GenAI engineering.",
        "roles": [{"role": "R1", "bullets": [{
            "evidence_ids": ["ACME_CHURN"],
            "headline": ["Customer Churn", "Gradient Boosting", "8% lower churn in pilot"],
            "details": ["Built and deployed a gradient-boosted churn model with weekly batch scoring."]}]}],
        "projects": [{"evidence_id": "SIDE_RAG",
                      "text": "Retrieval-augmented Q&A app over personal notes. Python, LangChain, FAISS."}],
        "skills": [{"label": "Languages & Data", "items": ["Python", "SQL", "Airflow", "AWS"]}],
        "changes": "Led with the churn work.",
    }
    return d | overrides


def detail(text):
    d = draft()
    d["roles"][0]["bullets"][0]["details"] = [text]
    return d


def ready(state, profile_median=7.0):
    """A state that has done scrape_job, match_skills and rate_profile."""
    state.artifacts["job"] = JobPosting(company="Acme Pay", role="Data Scientist", city="Singapore",
                                        must_have=["Python", "Churn modelling"], summary="Payments DS.")
    state.artifacts["jd_text"] = "We need a data scientist."
    state.artifacts["base_resume"] = BASE.model_copy(deep=True)
    state.artifacts["profile_rating"] = PanelResult(grades=[], median=profile_median, spread=1.0)
    state.calls.update({"scrape_job": 1, "match_skills": 1, "rate_profile": 1})
    state.settings = state.settings.model_copy(update={"grader_models": GRADERS})
    return state


def graders(*scores):
    return [by_model({m: a_grade(s, [f"fix from {m}"]) for m, s in zip(GRADERS, scores)})] * 3


# --- tailor_resume -------------------------------------------------------------------------------

def test_roles_come_from_the_profile_newest_first(example_profile):
    prof = example_profile.model_copy(deep=True)
    new = dict(type="work", company="Acme Bank", role="Senior Data Scientist", dates="Mar 2024 - Present",
               what_i_did="Leads churn work.")
    prof.experiences += [Experience(id="ACME_LEAD", **new),
                         Experience(id="ACME_TALK", **(new | {"dates": "Aug 2025", "what_i_did": "Gave a talk."})),
                         Experience(id="ACME_LEAD2", **(new | {"what_i_did": "Mentors juniors."}))]
    slots = role_slots(prof, BASE)
    assert [(s.key, s.title, s.dates) for s in slots] == [
        ("R1", "Senior Data Scientist", "Mar 2024 - Present"),  # a one-off date does not win
        ("R2", "Data Scientist", "2021 - 2024")]
    assert slots[0].evidence_ids == ["ACME_LEAD", "ACME_TALK", "ACME_LEAD2"] and slots[0].location == "Singapore"
    assert start_key("Oct 2026 - Present") == (2026, 10) and start_key("2021 - 2024") == (2021, 0)


def test_tailor_needs_the_profile_rating_first(make_state):
    state, _ = make_state()
    state.calls.update({"scrape_job": 1, "match_skills": 1})
    out = REGISTRY.execute("tailor_resume", {}, state)
    assert out.kind == "refused" and "call rate_profile first" in out.result["error"]


def test_tailor_fixes_structure_then_code_fills_every_fact(make_state):
    bad = draft(roles=[{"role": "R9", "bullets": [{"evidence_ids": ["SIDE_RAG"], "headline": ["x"], "details": ["y"]}]}])
    state, transport = make_state(bad, draft())
    out = REGISTRY.execute("tailor_resume", {}, ready(state))
    assert out.ok, out.result
    retry = transport.requests[1]["messages"][-1]["content"]
    assert "unknown role keys ['R9']" in retry and "missing ['R1']" in retry
    resume = state.versions[1]["resume"]
    emp = resume.experience[0]
    assert (emp.company, emp.location, emp.roles[0].title, emp.roles[0].dates) == \
        ("Acme Bank", "Singapore", "Data Scientist", "2021 - 2024")
    assert resume.projects[0].name == "Notes Q&A" and resume.projects[0].url == "https://github.com/example/notes-qa"
    assert resume.contact == BASE.contact and resume.education == BASE.education
    assert out.result["version"] == 1 and out.result["next"] == "Call validate_resume with version=1."
    prompt = transport.requests[0]["messages"][-1]["content"]
    assert "R1: Data Scientist at Acme Bank (2021 - 2024); may cite ACME_CHURN" in prompt
    assert "candidate@example.com" not in prompt  # contact details never go to the model
    with session() as s:
        assert s.query(ResumeVersion).filter_by(job_id=state.job_id, version=1).one().resume["name"] == BASE.name


def test_bullets_may_cite_only_their_own_role(make_state):
    d = draft()
    d["roles"][0]["bullets"][0]["evidence_ids"] = ["SIDE_RAG"]
    state, transport = make_state(d, draft())
    REGISTRY.execute("tailor_resume", {}, ready(state))
    assert "R1 bullets may cite only ['ACME_CHURN'], not ['SIDE_RAG']" in transport.requests[1]["messages"][-1]["content"]


def test_version_limit_and_feedback_preconditions(make_state):
    state, _ = make_state(draft())
    ready(state)
    assert "no resume version exists yet" in REGISTRY.execute("tailor_resume", {"feedback_from": 1}, state).result["error"]
    REGISTRY.execute("tailor_resume", {}, state)
    out = REGISTRY.execute("tailor_resume", {"feedback_from": 1}, state)
    assert out.kind == "refused" and "Call validate_resume with version=1 first" in out.result["error"]
    state.settings = state.settings.model_copy(update={"max_resume_versions": 1})
    assert "limit of 1 resume versions" in REGISTRY.execute("tailor_resume", {}, state).result["error"]


# --- validate_resume -----------------------------------------------------------------------------

@pytest.mark.parametrize("planted, rule", [
    ("Cut churn by 12% with a gradient-boosted model.", "number"),
    ("Built the churn model in PySpark with weekly batch scoring.", "technology"),
    ("Built and deployed a gradient-boosted churn model " + "with weekly batch scoring " * 10, "length"),
])
def test_planted_errors_are_caught_by_code(make_state, planted, rule):
    state, _ = make_state(detail(planted), CLEAN)
    REGISTRY.execute("tailor_resume", {}, ready(state))
    out = REGISTRY.execute("validate_resume", {"version": 1}, state)
    assert out.ok and not out.result["passed"]
    assert any(f"[{rule}]" in line for line in out.result["issues"]), out.result["issues"]
    assert "feedback_from=1" in out.result["next"]


def test_skill_not_in_profile_and_duplicates(make_state):
    d = draft(skills=[{"label": "Tools", "items": ["Python", "Kubernetes"]}])
    d["roles"][0]["bullets"][0]["details"] *= 2
    state, _ = make_state(d, CLEAN)
    REGISTRY.execute("tailor_resume", {}, ready(state))
    issues = REGISTRY.execute("validate_resume", {"version": 1}, state).result["issues"]
    assert any("[skill]" in i and "Kubernetes" in i for i in issues)
    assert any("[duplicate]" in i for i in issues)


def test_judge_unsupported_blocks_overstated_warns(make_state):
    path = "experience[0].roles[0].bullets[0].details[0]"
    review = {"claims": [{"path": "nope", "verdict": "unsupported", "reason": "r", "fix": "f"}]}
    fixed = {"claims": [{"path": path, "verdict": "overstated", "reason": "'deployed' vs pilot", "fix": "f"}],
             "language": [{"path": "summary", "problem": "vague", "fix": "f"}]}
    state, transport = make_state(draft(), review, fixed)
    REGISTRY.execute("tailor_resume", {}, ready(state))
    out = REGISTRY.execute("validate_resume", {"version": 1}, state)
    assert "unknown paths ['nope']" in transport.requests[2]["messages"][-1]["content"]
    assert out.result["passed"] and out.result["warnings"] == 2
    judge = transport.requests[1]["messages"]
    assert "[ACME_CHURN]" in judge[-1]["content"] and "8% lower churn in pilot" in judge[-1]["content"]

    blocked = {"claims": [{"path": path, "verdict": "unsupported", "reason": "no deployment", "fix": "f"}]}
    state, _ = make_state(draft(), blocked)
    REGISTRY.execute("tailor_resume", {}, ready(state))
    assert not REGISTRY.execute("validate_resume", {"version": 1}, state).result["passed"]


def test_rewrite_receives_all_feedback(make_state):
    state, transport = make_state(detail("Cut churn by 12%."), CLEAN, draft())
    ready(state)
    REGISTRY.execute("tailor_resume", {}, state)
    REGISTRY.execute("validate_resume", {"version": 1}, state)
    assert "has not passed validation (1 open error)" in REGISTRY.execute("render_pdf", {"version": 1}, state).result["error"]
    out = REGISTRY.execute("tailor_resume", {"feedback_from": 1}, state)
    assert out.result["version"] == 2
    prompt = transport.requests[2]["messages"][-1]["content"]
    assert "PREVIOUS VERSION v1" in prompt and "Cut churn by 12%." in prompt
    assert "MUST FIX: experience[0].roles[0].bullets[0].details[0] [number] '12%' does not appear" in prompt
    with session() as s:
        assert s.query(ResumeVersion).filter_by(job_id=state.job_id, version=2).one().feedback_from == 1


# --- render_pdf, check_pdf, grade_resume (real LaTeX) --------------------------------------------

def test_full_loop_renders_checks_and_grades(make_state):
    state, transport = make_state(draft(), CLEAN, *graders(6.0, 7.0, 8.0))
    ready(state, profile_median=7.2)
    for tool, args in (("tailor_resume", {}), ("validate_resume", {"version": 1})):
        assert REGISTRY.execute(tool, args, state).ok
    assert "has not been rendered" in REGISTRY.execute("check_pdf", {"version": 1}, state).result["error"]
    assert REGISTRY.execute("render_pdf", {"version": 1}, state).result["pages"] == 1
    assert "has not been checked" in REGISTRY.execute("grade_resume", {"version": 1}, state).result["error"]
    check = REGISTRY.execute("check_pdf", {"version": 1}, state)
    assert check.result["passed"] and check.result["space_left_pct"] > 30, check.result
    out = REGISTRY.execute("grade_resume", {"version": 1}, state)
    assert out.result["resume_grade"]["median"] == 7.0 and out.result["meets_profile_level"]  # 7.0 >= 7.2 - 0.5
    assert "8% lower churn in pilot" in transport.requests[-1]["messages"][-1]["content"]  # graders read the PDF
    with session() as s:
        row = s.query(ResumeVersion).filter_by(job_id=state.job_id, version=1).one()
        assert row.passed and row.page_count == 1 and row.median == 7.0 and row.pdf_check["passed"]
        assert row.preview_path.endswith("v1.png")


def test_two_pages_fail_the_check_and_block_grading(make_state):
    long = draft()
    bullet = long["roles"][0]["bullets"][0]
    long["roles"][0]["bullets"] = [copy.deepcopy(bullet) for _ in range(40)]
    for i, b in enumerate(long["roles"][0]["bullets"]):
        b["details"] = [f"Built and deployed a gradient-boosted churn model with weekly batch scoring, part {chr(65 + i % 26)}{chr(65 + i // 26)}."]
    state, _ = make_state(long)
    ready(state)
    REGISTRY.execute("tailor_resume", {}, state)
    state.versions[1]["validation"] = {"passed": True, "issues": []}  # skip the judge for this layout test
    assert REGISTRY.execute("render_pdf", {"version": 1}, state).result["pages"] == 2
    check = REGISTRY.execute("check_pdf", {"version": 1}, state)
    assert not check.result["passed"] and "lines spill onto page 2" in check.result["issues"][0]
    out = REGISTRY.execute("grade_resume", {"version": 1}, state)
    assert out.kind == "refused" and "feedback_from=1" in out.result["error"]


# --- choosing the best version -------------------------------------------------------------------

def v(valid=True, checked=True, median=None):
    out = {"validation": {"passed": valid, "issues": []}, "check": {"passed": checked}}
    if median is not None:
        out["grades"] = PanelResult(grades=[], median=median)
    return out


def test_best_version_rule():
    choice = best_version({1: v(median=6.0), 2: v(median=7.0), 3: v(valid=False, median=9.0)}, 7.2, 0.5)
    assert (choice.version, choice.accepted, choice.flags) == (2, True, [])
    choice = best_version({1: v(median=6.0), 2: v(median=6.0)}, 7.2, 0.5)
    assert (choice.version, choice.accepted, choice.flags) == (2, False, ["below_profile_ceiling"])
    assert best_version({1: v(), 2: v(checked=False)}, 7.0, 0.5).flags == ["not_graded"]
    assert best_version({1: v(checked=False)}, 7.0, 0.5).flags == ["pdf_check_not_passed"]
    assert best_version({1: v(valid=False)}, 7.0, 0.5).version is None


def test_version_numbers_continue_across_runs(make_state):
    state, _ = make_state(draft())
    ready(state)
    with session() as s:
        s.add(ResumeVersion(job_id=state.job_id, version=3, resume={}))
        s.commit()
    assert REGISTRY.execute("tailor_resume", {}, state).result["version"] == 4


def test_new_columns_are_added_to_an_old_database(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE resume_versions (id INTEGER PRIMARY KEY, job_id INTEGER, version INTEGER, "
                   "resume JSON, passed BOOLEAN)")
    init_db(f"sqlite:///{path.as_posix()}")
    with sqlite3.connect(path) as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(resume_versions)")}
    assert {"pdf_check", "feedback_from", "run_id"} <= columns
