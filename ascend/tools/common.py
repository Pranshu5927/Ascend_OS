"""Helpers shared by the job-agent tools."""

from ascend.agent.state import RunState
from ascend.db.models import Analysis, Job
from ascend.db.session import session
from ascend.profile import Profile, load_profile
from ascend.tools.registry import ToolError


def untrusted(label: str, text: str) -> str:
    """Wrap outside text (web pages, search results, emails) so the model treats it as data."""
    text = text.replace("</untrusted>", "</ untrusted>")
    return f'<untrusted source="{label}">\n{text}\n</untrusted>'


def job_row(state: RunState) -> Job:
    if state.job_id is None:
        raise ToolError("This run has no job attached.")
    with session() as s:
        job = s.get(Job, state.job_id)
        if job is None:
            raise ToolError(f"Job {state.job_id} no longer exists.")
        return job


def update_job(state: RunState, **fields) -> None:
    with session() as s:
        job = s.get(Job, state.job_id)
        for k, v in fields.items():
            setattr(job, k, v)
        s.commit()


def update_analysis(state: RunState, **fields) -> None:
    with session() as s:
        analysis = s.query(Analysis).filter_by(job_id=state.job_id).one_or_none()
        if analysis is None:
            analysis = Analysis(job_id=state.job_id)
            s.add(analysis)
        for k, v in fields.items():
            setattr(analysis, k, v)
        s.commit()


def profile(state: RunState) -> Profile:
    if "profile" not in state.artifacts:
        state.artifacts["profile"] = load_profile()
    return state.artifacts["profile"]


def need(state: RunState, *names: str) -> str | None:
    """Precondition helper: the named tools must have succeeded already."""
    missing = [n for n in names if not state.calls.get(n)]
    if missing:
        return f"call {' and '.join(missing)} first."
    return None
