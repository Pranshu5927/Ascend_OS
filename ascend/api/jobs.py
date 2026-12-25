"""Job endpoints: cards, detail, edits, comments, reruns and resume files."""

from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import selectinload

from ascend.api.schemas import (EventOut, JobCard, JobDetail, JobPatch, NewJob, NewJobResult, NewNote, ResumeOut,
                                RunBrief, RunStarted, SalaryOut, AnalysisOut)
from ascend.db.models import Event, Job, ResumeVersion, RunStep, Status
from ascend.db.session import session
from ascend.jobs import JobInputError, create_job

router = APIRouter(prefix="/jobs", tags=["jobs"])

SORTS = {"consider": lambda j: (j.consider_score is None, -(j.consider_score or 0)),
         "created": lambda j: -j.created_at.timestamp()}
EDITABLE = {s.value for s in Status} - {Status.processing, Status.failed}


def _resume(r: ResumeVersion) -> ResumeOut:
    out = ResumeOut.model_validate(r)
    out.has_pdf = bool(r.pdf_path and Path(r.pdf_path).exists())
    out.has_preview = bool(r.preview_path and Path(r.preview_path).exists())
    return out


def signatures(s, run_ids: list[int]) -> dict[int, str]:
    """Each run's steps as letters, so the board can draw a run's barcode without its trace."""
    out: dict[int, list[str]] = {i: [] for i in run_ids}
    if not run_ids:
        return {}
    rows = s.query(RunStep.run_id, RunStep.type, RunStep.content).filter(RunStep.run_id.in_(run_ids)) \
        .order_by(RunStep.run_id, RunStep.seq)
    for run_id, kind, content in rows:
        if kind == "tool_result":
            out[run_id].append("x" if content.get("error") or content.get("ok") is False else "r")
        else:
            out[run_id].append({"thought": "t", "tool_call": "c", "final": "f"}.get(kind, "e"))
    return {k: "".join(v) for k, v in out.items()}


def _brief(run, sigs: dict[int, str]) -> RunBrief:
    out = RunBrief.model_validate(run)
    out.signature = sigs.get(run.id)
    return out


def card(job: Job, model=JobCard, sigs: dict[int, str] | None = None):
    best = next((r for r in job.resumes if r.is_best), None)
    data = {c: getattr(job, c) for c in model.model_fields if hasattr(Job, c) and c not in
            ("salary", "analysis", "resumes", "events", "runs")}
    out = model(**data, profile_median=job.analysis.profile_median if job.analysis else None,
                resume_median=best.median if best else None, best_version=best.version if best else None,
                salary=SalaryOut.model_validate(job.salary) if job.salary else None,
                latest_run=_brief(job.runs[-1], sigs or {}) if job.runs else None)
    return out


def _load(s, job_id: int) -> Job:
    job = s.get(Job, job_id, options=[selectinload(Job.resumes), selectinload(Job.events), selectinload(Job.runs),
                                      selectinload(Job.analysis), selectinload(Job.salary)])
    if job is None:
        raise HTTPException(404, f"No job {job_id}.")
    return job


@router.post("", response_model=NewJobResult)
def add_job(body: NewJob, request: Request) -> NewJobResult:
    try:
        job_id, created = create_job(body.url, body.jd_text, body.company, body.role)
    except JobInputError as e:
        raise HTTPException(422, str(e)) from e
    run_id = None
    if created:
        run_id = request.app.state.start_job_run(job_id)
    return NewJobResult(job_id=job_id, run_id=run_id, created=created)


@router.get("", response_model=list[JobCard])
def list_jobs(status: str | None = None, sort: str = "consider") -> list[JobCard]:
    if sort not in SORTS:
        raise HTTPException(422, f"sort must be one of {sorted(SORTS)}")
    with session() as s:
        q = s.query(Job).filter_by(user_id=1).options(
            selectinload(Job.resumes), selectinload(Job.runs), selectinload(Job.analysis), selectinload(Job.salary))
        if status:
            q = q.filter(Job.status.in_(status.split(",")))
        jobs = q.all()
        sigs = signatures(s, [j.runs[-1].id for j in jobs if j.runs])
        return [card(j, sigs=sigs) for j in sorted(jobs, key=SORTS[sort])]


@router.get("/{job_id}", response_model=JobDetail)
def get_job(job_id: int) -> JobDetail:
    with session() as s:
        job = _load(s, job_id)
        sigs = signatures(s, [r.id for r in job.runs])
        out = card(job, JobDetail, sigs)
        out.analysis = AnalysisOut.model_validate(job.analysis) if job.analysis else None
        out.resumes = [_resume(r) for r in job.resumes]
        out.events = [EventOut.model_validate(e) for e in job.events]
        out.runs = [_brief(r, sigs) for r in job.runs]
        return out


@router.patch("/{job_id}", response_model=JobCard)
def edit_job(job_id: int, body: JobPatch) -> JobCard:
    with session() as s:
        job = _load(s, job_id)
        if body.status is not None and body.status != job.status:
            if body.status not in EDITABLE:
                raise HTTPException(422, f"status must be one of {sorted(EDITABLE)}")
            s.add(Event(job_id=job_id, kind="status_change", author="me", text=f"Status: {job.status} -> {body.status}",
                        data={"from": job.status, "to": body.status}))
            job.status = body.status
            if body.status == Status.applied and job.applied_at is None and body.applied_at is None:
                job.applied_at = datetime.now(timezone.utc)
        if body.applied_at is not None:
            job.applied_at = body.applied_at
        s.commit()
        return card(_load(s, job_id))


@router.post("/{job_id}/events", response_model=EventOut)
def add_note(job_id: int, body: NewNote) -> EventOut:
    with session() as s:
        _load(s, job_id)
        event = Event(job_id=job_id, kind="note", author="me", text=body.text.strip())
        s.add(event)
        s.commit()
        return EventOut.model_validate(event)


@router.post("/{job_id}/rerun", response_model=RunStarted)
def rerun(job_id: int, request: Request) -> RunStarted:
    with session() as s:
        job = _load(s, job_id)
        if job.runs and job.runs[-1].status == "running":
            raise HTTPException(409, f"Run {job.runs[-1].id} is still running.")
    return RunStarted(run_id=request.app.state.start_job_run(job_id))


def _version(job_id: int, version: int) -> ResumeVersion:
    with session() as s:
        row = s.query(ResumeVersion).filter_by(job_id=job_id, version=version).one_or_none()
        if row is None:
            raise HTTPException(404, f"Job {job_id} has no resume v{version}.")
        return row


@router.get("/{job_id}/resumes/{version}.pdf", response_class=FileResponse)
def resume_pdf(job_id: int, version: int):
    row = _version(job_id, version)
    if not row.pdf_path or not Path(row.pdf_path).exists():
        raise HTTPException(404, f"v{version} was not rendered.")
    with session() as s:
        company = (s.get(Job, job_id).company or "resume").replace(" ", "_")
    return FileResponse(row.pdf_path, media_type="application/pdf", filename=f"{company}_v{version}.pdf",
                        content_disposition_type="inline")


@router.get("/{job_id}/resumes/{version}.png", response_class=FileResponse)
def resume_png(job_id: int, version: int):
    row = _version(job_id, version)
    if not row.preview_path or not Path(row.preview_path).exists():
        raise HTTPException(404, f"v{version} has no preview.")
    return FileResponse(row.preview_path, media_type="image/png")


@router.post("/{job_id}/resumes/{version}/submit", response_model=ResumeOut)
def mark_submitted(job_id: int, version: int) -> ResumeOut:
    _version(job_id, version)
    with session() as s:
        for row in s.query(ResumeVersion).filter_by(job_id=job_id):
            row.is_submitted = row.version == version
        s.add(Event(job_id=job_id, kind="system", author="me", text=f"Applied with resume v{version}."))
        s.commit()
        return _resume(s.query(ResumeVersion).filter_by(job_id=job_id, version=version).one())
