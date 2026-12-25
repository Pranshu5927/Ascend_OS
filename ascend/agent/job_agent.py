"""The job agent: the tools, the instructions, when it may finish, and what happens when it stops."""

from collections.abc import Callable
from pathlib import Path

from ascend.agent.loop import AgentSpec, RunResult, run_agent
from ascend.agent.state import RunState
from ascend.agent.trace import Tracer, start_run
from ascend.config import Settings, get_settings
from ascend.db.models import Event, Job, Run, Status
from ascend.db.session import session
from ascend.llm.client import LLM
from ascend.tools import (check_pdf, goal_fit, grade_resume, match_skills, rate_profile, render_pdf,
                          research_salary, save_card, scrape_job, tailor_resume, validate_resume)
from ascend.tools.registry import Registry

INSTRUCTIONS = (Path(__file__).parent / "prompts" / "job_agent.md").read_text(encoding="utf-8")

TOOLS = [scrape_job.TOOL, match_skills.TOOL, rate_profile.TOOL, goal_fit.TOOL, research_salary.TOOL,
         tailor_resume.TOOL, validate_resume.TOOL, render_pdf.TOOL, check_pdf.TOOL, grade_resume.TOOL,
         save_card.TOOL]


def can_finish(state: RunState) -> str | None:
    if state.calls.get("save_card"):
        return None
    if state.attempts.get("scrape_job") and not state.calls.get("scrape_job"):
        return None  # the posting could not be read: nothing to save, tell the user instead
    return "the card is not saved yet. Call save_card (it says what is still missing)."


def on_stop(state: RunState, reason: str) -> None:
    """A limit stopped the run: save a card from whatever exists, marked for review."""
    if "job" in state.artifacts:
        save_card.finalize(state, Status.needs_review, stop_reason=reason, write_summary=False)
    else:
        _set_status(state.job_id, Status.failed, f"Run stopped before the posting was read: {reason}.")


def _set_status(job_id: int, status: str, note: str) -> None:
    with session() as s:
        job = s.get(Job, job_id)
        job.status = status
        s.add(Event(job_id=job_id, kind="system", author="agent", text=note))
        s.commit()


def spec(settings: Settings) -> AgentSpec:
    return AgentSpec(name="job", instructions=INSTRUCTIONS, registry=Registry(TOOLS),
                     model=settings.orchestrator_model, can_finish=can_finish, on_stop=on_stop)


def goal_for(job_id: int) -> str:
    with session() as s:
        job = s.get(Job, job_id)
        source = f"The posting URL is {job.url}." if job.url else "The user pasted the JD text."
    return (f"Process job {job_id}. {source} Analyse the fit, research the salary, produce a verified "
            "one-page resume and save the card.")


def prepare(job_id: int) -> int:
    """Create the run row, so a caller (the API) can return its id before the run starts."""
    with session() as s:
        s.get(Job, job_id).status = Status.processing
        s.commit()
    return start_run("job", goal_for(job_id), job_id)


def execute(run_id: int, settings: Settings | None = None, llm: LLM | None = None,
            listener: Callable[[dict], None] | None = None) -> RunResult:
    settings = settings or get_settings()
    with session() as s:
        run = s.get(Run, run_id)
        job_id, goal = run.job_id, run.goal
    tracer = Tracer(run_id, settings.storage_dir / "runs", listener)
    state = RunState(run_id=run_id, settings=settings, llm=llm or LLM(api_key=settings.openai_api_key), job_id=job_id)
    state.llm = state.llm.with_recorder(tracer.recorder(state))
    try:
        result = run_agent(spec(settings), goal, state, tracer)
    except Exception as e:  # a bug outside the tools: record it rather than leave the run "running"
        tracer.step("error", {"message": f"{type(e).__name__}: {e}"})
        tracer.finish("failed", f"{type(e).__name__}: {e}")
        result = RunResult("failed", None, tracer.seq)

    if not state.calls.get("save_card") and result.status != "stopped":  # on_stop already saved
        if "job" in state.artifacts:
            save_card.finalize(state, Status.needs_review, stop_reason=f"run {result.status}", write_summary=False)
        else:
            _set_status(job_id, Status.failed, result.answer or "The posting could not be read.")
    return result


def run_job(job_id: int, **kwargs) -> tuple[int, RunResult]:
    run_id = prepare(job_id)
    return run_id, execute(run_id, **kwargs)
