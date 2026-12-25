"""Response and request shapes. They define the OpenAPI schema the frontend's types are generated from."""

from datetime import datetime, timezone
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

# SQLite stores times without a zone; they are UTC, so say so (the browser shows local time).
UTC = Annotated[datetime, AfterValidator(lambda d: d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d)]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class SalaryOut(Out):
    currency: str | None
    min: float | None
    max: float | None
    mean: float | None
    median: float | None
    n_points: int
    confidence: str
    data_points: list[dict[str, Any]] = []


class RunBrief(Out):
    id: int
    kind: str
    status: str
    steps: int
    cost_usd: float
    cost_unknown: bool
    started_at: UTC
    ended_at: UTC | None
    error: str | None
    signature: str | None = Field(None, description="One letter per step: t thought, c call, r result, "
                                  "x refused or failed result, f final, e error")


class JobCard(Out):
    id: int
    url: str | None
    company: str | None
    role: str | None
    city: str | None
    country: str | None
    status: str
    consider_score: float | None
    recommendation: str | None
    summary: str | None
    flags: list[str]
    salary_posted: str | None
    profile_median: float | None = None
    resume_median: float | None = None
    best_version: int | None = None
    salary: SalaryOut | None = None
    applied_at: UTC | None
    created_at: UTC
    latest_run: RunBrief | None = None


class AnalysisOut(Out):
    strengths: list[dict[str, Any]]
    gaps: list[dict[str, Any]]
    coverage: float | None
    profile_grades: list[dict[str, Any]]
    profile_median: float | None
    goal_fit: dict[str, Any] | None


class ResumeOut(Out):
    version: int
    run_id: int | None
    feedback_from: int | None
    passed: bool
    validation: dict[str, Any] | None
    grades: list[dict[str, Any]]
    median: float | None
    page_count: int | None
    pdf_check: dict[str, Any] | None
    has_pdf: bool = False
    has_preview: bool = False
    is_best: bool
    is_submitted: bool
    created_at: UTC


class EventOut(Out):
    id: int
    kind: str
    text: str
    author: str
    email_id: str | None
    data: dict[str, Any] | None
    created_at: UTC


class JobDetail(JobCard):
    jd_text: str | None
    posting: dict[str, Any] | None
    analysis: AnalysisOut | None = None
    resumes: list[ResumeOut] = []
    events: list[EventOut] = []
    runs: list[RunBrief] = []


class StepOut(Out):
    seq: int
    type: str
    tool: str | None
    content: dict[str, Any]
    latency_ms: int | None
    cost_usd: float | None
    created_at: UTC


class RunDetail(RunBrief):
    job_id: int | None
    goal: str
    tokens_in: int
    tokens_out: int
    trace: list[StepOut] = []


class NewJob(BaseModel):
    url: str | None = Field(None, description="Company careers-page URL")
    jd_text: str | None = Field(None, description="The job description, pasted")
    company: str | None = None
    role: str | None = None


class NewJobResult(BaseModel):
    job_id: int
    run_id: int | None
    created: bool


class JobPatch(BaseModel):
    status: str | None = None
    applied_at: datetime | None = None


class NewNote(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class RunStarted(BaseModel):
    run_id: int


class Health(BaseModel):
    ok: bool
    database: bool
    tectonic: bool
    openai_key: bool
    tavily_key: bool
    gmail_connected: bool
