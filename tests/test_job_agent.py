"""The whole job agent, end to end, with a scripted model and real LaTeX."""

import json

import pytest

from ascend import salary
from ascend.agent import job_agent
from ascend.config import Settings
from ascend.db.models import Job, Run, RunStep
from ascend.db.session import init_db, session
from ascend.jobs import JobInputError, create_job
from ascend.llm.client import LLM
from ascend.profile import load_base_resume, load_goals, load_profile
from ascend.salary import Source
from tests.conftest import ROOT
from tests.fakes import ScriptedTransport
from tests.test_tools_analysis import a_grade
from tests.test_tools_resume import CLEAN, detail, draft

POSTING = {"company": "Acme Pay", "role": "Data Scientist", "city": "Singapore", "country": "Singapore",
           "salary_posted": "SGD 7,000 - 9,000 a month", "must_have": ["Python", "Churn modelling"],
           "summary": "Payments DS."}
MATCHES = {"matches": [
    {"requirement": "Python", "kind": "must", "status": "strong", "experience_ids": ["ACME_CHURN"],
     "evidence_quote": "Python", "note": "Used at work."},
    {"requirement": "Churn modelling", "kind": "must", "status": "strong", "experience_ids": ["ACME_CHURN"],
     "evidence_quote": "gradient-boosted churn model", "note": "Core work."}]}
GOAL = {"score": 7, "role_rank": 1, "location": "primary", "company_tier": "other",
        "aligned": [{"goal": "Data Scientist", "evidence": "Title"}], "summary": "Aligned."}


def step(tool=None, args=None, answer=None, thought="next"):
    if answer:
        return {"thought": "done", "action": "final", "answer": answer}
    return {"thought": thought, "action": "tool", "tool": tool, "args": args or {}}


class Router:
    """Answers each model call by which prompt is asking, so tool order and grader threads don't matter."""

    def __init__(self, steps, drafts):
        self.steps, self.drafts = list(steps), list(drafts)

    def __call__(self, model, messages):
        system = messages[0]["content"]
        if "job-application agent" in system:
            return self.steps.pop(0)
        for marker, reply in (("extract job postings", POSTING), ("match job requirements", MATCHES),
                              ("hiring manager", a_grade(7.5)), ("career goals", GOAL),
                              ("salary data points", {"points": []}), ("check a tailored resume", CLEAN),
                              ("summary on a job card", {"summary": "Worth applying."})):
            if marker in system:
                return reply
        if "content of a one-page resume" in system:
            return self.drafts.pop(0)
        raise AssertionError(f"unexpected prompt: {system[:80]}")


@pytest.fixture
def agent_env(tmp_path, monkeypatch):
    init_db(f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    settings = Settings(storage_dir=tmp_path, openai_api_key="", tavily_api_key="k",
                        grader_models=["g1", "g2", "g3"])
    monkeypatch.setattr(salary, "tavily_search", lambda q, key: [Source("https://x.example", "t", "no figures")])
    monkeypatch.setattr("ascend.tools.common.load_profile", lambda: load_profile(ROOT / "data" / "profile.example.json"))
    monkeypatch.setattr("ascend.tools.tailor_resume.load_base_resume",
                        lambda: load_base_resume(ROOT / "data" / "resume.example.json"))
    monkeypatch.setattr("ascend.tools.save_card.load_goals", lambda: load_goals(ROOT / "data" / "goals.example.json"))
    monkeypatch.setattr("ascend.tools.goal_fit.load_goals", lambda: load_goals(ROOT / "data" / "goals.example.json"))

    def run(steps, drafts=(), **job):
        router = Router(steps, drafts)
        llm = LLM(transport=ScriptedTransport(*[router] * 200))
        job_id, _ = create_job(**(job or {"jd_text": "Data Scientist at Acme Pay..."}))
        printed = []
        run_id, result = job_agent.run_job(job_id, settings=settings, llm=llm, listener=printed.append)
        with session() as s:
            trace = [(x.type, x.tool, x.content) for x in s.query(RunStep).filter_by(run_id=run_id).order_by(RunStep.seq)]
            job = s.get(Job, job_id)
            job.best = [r.version for r in job.resumes if r.is_best]
            return result, trace, job, s.get(Run, run_id), printed

    run.settings = settings
    return run


def test_full_run_with_a_refusal_and_a_rewrite(agent_env):
    steps = [step("scrape_job"), step("match_skills"), step("rate_profile"), step("goal_fit"),
             step("research_salary"), step("tailor_resume"), step("validate_resume", {"version": 1}),
             step("render_pdf", {"version": 1}),                       # refused: v1 failed validation
             step("tailor_resume", {"feedback_from": 1}), step("validate_resume", {"version": 2}),
             step("render_pdf", {"version": 2}), step("check_pdf", {"version": 2}),
             step("grade_resume", {"version": 2}),
             step(answer="too early?"),                                 # refused: card not saved
             step("save_card"), step(answer="Acme Pay, Data Scientist: worth applying, resume v2.")]
    result, trace, job, run, printed = agent_env(steps, [detail("Cut churn by 12%."), draft()])
    assert result.status == "done", trace[-3:]
    results = {(tool, c.get("kind")) for t, tool, c in trace if t == "tool_result"}
    assert ("render_pdf", "refused") in results and ("(finish)", None) in results
    assert ("research_salary", "ok") in results
    assert job.status == "drafted" and job.recommendation and job.company == "Acme Pay"
    assert job.best == [2]
    assert run.status == "done" and len(printed) == len(trace)


def test_unreadable_posting_lets_the_agent_finish_and_marks_the_job_failed(agent_env, monkeypatch):
    from ascend.scrape import ScrapeError
    monkeypatch.setattr("ascend.tools.scrape_job.get_posting",
                        lambda url: (_ for _ in ()).throw(ScrapeError("Login needed. Ask the user to paste the JD text.")))
    result, trace, job, run, _ = agent_env([step("scrape_job"), step(answer="Please paste the JD text.")],
                                           url="https://careers.example.com/1")
    assert result.status == "done" and job.status == "failed"


def test_step_limit_saves_a_card_for_review(agent_env):
    steps = [step("scrape_job"), step("match_skills"), step("rate_profile")] + [step("goal_fit")] * 40
    result, trace, job, run, _ = agent_env(steps)
    assert result.status == "stopped"
    assert job.status == "needs_review" and any(f.startswith("stopped: step limit") for f in job.flags)


def test_create_job_dedupes_urls_and_needs_input(agent_env):
    a, created = create_job(url="https://careers.example.com/9")
    b, again = create_job(url="https://careers.example.com/9")
    assert created and not again and a == b
    with pytest.raises(JobInputError):
        create_job()
    with pytest.raises(JobInputError):
        create_job(url="ftp://x")
