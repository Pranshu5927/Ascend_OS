"""Database tables. Every row belongs to a user, so the schema is ready for more than one."""

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


class Status(StrEnum):
    processing = "processing"
    drafted = "drafted"
    needs_review = "needs_review"  # the run stopped early; the card holds what exists
    applied = "applied"
    assessment = "assessment"
    interview = "interview"
    offer = "offer"
    rejected = "rejected"
    withdrawn = "withdrawn"
    no_response = "no_response"
    failed = "failed"


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))


class Owned:
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), default=1, index=True)


class Job(Owned, Base):
    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("user_id", "url"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    url: Mapped[str | None] = mapped_column(String(2000))
    company: Mapped[str | None] = mapped_column(String(200))
    role: Mapped[str | None] = mapped_column(String(300))
    city: Mapped[str | None] = mapped_column(String(200))
    country: Mapped[str | None] = mapped_column(String(100))
    jd_text: Mapped[str | None] = mapped_column(Text)
    posting: Mapped[dict[str, Any] | None]  # extracted JobPosting fields
    salary_posted: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default=Status.processing)
    applied_at: Mapped[datetime | None]
    consider_score: Mapped[float | None]
    recommendation: Mapped[str | None] = mapped_column(String(40))
    summary: Mapped[str | None] = mapped_column(Text)
    flags: Mapped[list[Any]] = mapped_column(default=list)
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)

    analysis: Mapped["Analysis | None"] = relationship(back_populates="job", cascade="all, delete-orphan")
    salary: Mapped["SalaryEstimate | None"] = relationship(back_populates="job", cascade="all, delete-orphan")
    resumes: Mapped[list["ResumeVersion"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", order_by="ResumeVersion.version")
    events: Mapped[list["Event"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", order_by="Event.created_at")
    runs: Mapped[list["Run"]] = relationship(back_populates="job", order_by="Run.started_at")


class Analysis(Owned, Base):
    __tablename__ = "analyses"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), unique=True)
    strengths: Mapped[list[Any]] = mapped_column(default=list)
    gaps: Mapped[list[Any]] = mapped_column(default=list)
    coverage: Mapped[float | None]
    profile_grades: Mapped[list[Any]] = mapped_column(default=list)
    profile_median: Mapped[float | None]
    goal_fit: Mapped[dict[str, Any] | None]
    job: Mapped[Job] = relationship(back_populates="analysis")


class SalaryEstimate(Owned, Base):
    __tablename__ = "salary_estimates"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), unique=True)
    currency: Mapped[str | None] = mapped_column(String(10))
    min: Mapped[float | None]
    max: Mapped[float | None]
    mean: Mapped[float | None]
    median: Mapped[float | None]
    n_points: Mapped[int] = mapped_column(default=0)
    confidence: Mapped[str] = mapped_column(String(10), default="low")
    data_points: Mapped[list[Any]] = mapped_column(default=list)
    job: Mapped[Job] = relationship(back_populates="salary")


class ResumeVersion(Owned, Base):
    __tablename__ = "resume_versions"
    __table_args__ = (UniqueConstraint("job_id", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    version: Mapped[int]
    run_id: Mapped[int | None] = mapped_column(ForeignKey("runs.id"))
    feedback_from: Mapped[int | None]  # the version this one rewrote
    resume: Mapped[dict[str, Any]]
    validation: Mapped[dict[str, Any] | None]
    passed: Mapped[bool] = mapped_column(default=False)
    grades: Mapped[list[Any]] = mapped_column(default=list)
    median: Mapped[float | None]
    pdf_path: Mapped[str | None] = mapped_column(String(500))
    preview_path: Mapped[str | None] = mapped_column(String(500))
    page_count: Mapped[int | None]
    pdf_check: Mapped[dict[str, Any] | None]
    is_best: Mapped[bool] = mapped_column(default=False)
    is_submitted: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=now)
    job: Mapped[Job] = relationship(back_populates="resumes")


class Run(Owned, Base):
    __tablename__ = "runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id"))
    kind: Mapped[str] = mapped_column(String(10))  # job | email
    goal: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | done | stopped | failed
    steps: Mapped[int] = mapped_column(default=0)
    tokens_in: Mapped[int] = mapped_column(default=0)
    tokens_out: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float] = mapped_column(default=0.0)
    cost_unknown: Mapped[bool] = mapped_column(default=False)  # a model without a price was used
    started_at: Mapped[datetime] = mapped_column(default=now)
    ended_at: Mapped[datetime | None]
    error: Mapped[str | None] = mapped_column(Text)
    job: Mapped[Job | None] = relationship(back_populates="runs")
    trace: Mapped[list["RunStep"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="RunStep.seq")


class RunStep(Base):
    __tablename__ = "run_steps"
    __table_args__ = (UniqueConstraint("run_id", "seq"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), index=True)
    seq: Mapped[int]
    type: Mapped[str] = mapped_column(String(20))  # thought | tool_call | tool_result | final | error
    tool: Mapped[str | None] = mapped_column(String(60))
    content: Mapped[dict[str, Any]]
    latency_ms: Mapped[int | None]
    cost_usd: Mapped[float | None]
    created_at: Mapped[datetime] = mapped_column(default=now)
    run: Mapped[Run] = relationship(back_populates="trace")


class LLMCall(Base):
    __tablename__ = "llm_calls"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("runs.id"), index=True)
    step_seq: Mapped[int | None]
    purpose: Mapped[str] = mapped_column(String(80))
    model: Mapped[str] = mapped_column(String(80))
    messages: Mapped[list[Any]]
    response: Mapped[str] = mapped_column(Text)
    tokens_in: Mapped[int]
    tokens_out: Mapped[int]
    tokens_cached: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float | None]
    latency_ms: Mapped[int]
    attempt: Mapped[int]
    valid: Mapped[bool]
    errors: Mapped[list[Any]] = mapped_column(default=list)
    created_at: Mapped[datetime] = mapped_column(default=now)


class Event(Owned, Base):
    """The comment log on a job: your notes, status changes, emails and system notes."""

    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # note | status_change | email | system | suggestion
    text: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any] | None]
    email_id: Mapped[str | None] = mapped_column(String(100))
    author: Mapped[str] = mapped_column(String(10), default="me")  # me | agent
    created_at: Mapped[datetime] = mapped_column(default=now)
    job: Mapped[Job] = relationship(back_populates="events")


class EmailSync(Owned, Base):
    __tablename__ = "email_sync"
    id: Mapped[int] = mapped_column(primary_key=True)
    history_id: Mapped[str | None] = mapped_column(String(40))
    last_synced_at: Mapped[datetime | None]


class ProcessedEmail(Owned, Base):
    __tablename__ = "processed_emails"
    id: Mapped[int] = mapped_column(primary_key=True)
    gmail_id: Mapped[str] = mapped_column(String(100), unique=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id"))
    category: Mapped[str | None] = mapped_column(String(30))
    confidence: Mapped[float | None]
    applied: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=now)
