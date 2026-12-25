"""Tool: read the job posting (from its URL, or the text the user pasted) into structured fields."""

from pydantic import BaseModel, ConfigDict, Field

from ascend.agent.state import RunState
from ascend.db.models import Job
from ascend.db.session import session
from ascend.scrape import ScrapeError, get_posting
from ascend.tools.common import job_row, untrusted, update_job
from ascend.tools.registry import Tool, ToolError

MAX_JD_CHARS = 20_000


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str | None = Field(None, description="Careers-page URL. Omit when the user pasted the JD text.")


class JobPosting(BaseModel):
    company: str = Field(min_length=1)
    role: str = Field(min_length=1)
    city: str | None = None
    country: str | None = None
    work_mode: str | None = Field(None, description="onsite, hybrid or remote, if stated")
    salary_posted: str | None = Field(None, description="Salary exactly as the posting states it, or null")
    years_required: str | None = Field(None, description="Years of experience asked for, as stated, or null")
    seniority: str | None = None
    must_have: list[str] = Field(min_length=1, description="Required skills, tools and experience, one per item")
    nice_to_have: list[str] = []
    responsibilities: list[str] = []
    summary: str = Field(description="Two sentences: what the role is and what it needs most")


SYSTEM = """You extract job postings into structured fields.
Use only what the posting says. Do not infer a salary, location or requirement that is not stated:
use null or an empty list instead. Split requirements into short separate items, keeping the
posting's own wording for skills and tools. 'must_have' holds requirements the posting presents as
required; 'nice_to_have' holds preferred, bonus or 'plus' items."""


def run(args: Args, state: RunState) -> dict:
    job = job_row(state)
    url = args.url or job.url
    method = "pasted"
    if url:
        try:
            page = get_posting(url)
        except ScrapeError as e:
            if job.jd_text:  # fall back to text the user pasted alongside the link
                text = job.jd_text
            else:
                raise ToolError(str(e)) from e
        else:
            text, method = page.text, page.method
    elif job.jd_text:
        text = job.jd_text
    else:
        raise ToolError("No URL and no pasted text for this job. Ask the user for one of them.")

    text = text[:MAX_JD_CHARS]
    result = state.llm.call_json(
        model=state.settings.utility_model, system=SYSTEM, schema=JobPosting, purpose="scrape_job:extract",
        messages=[{"role": "user", "content": untrusted("job posting", text)}],
    )
    posting = result.data
    state.artifacts["job"] = posting
    state.artifacts["jd_text"] = text
    fields = dict(company=posting.company, role=posting.role, city=posting.city, country=posting.country,
                  salary_posted=posting.salary_posted, jd_text=text, posting=posting.model_dump())
    if url and not job.url:  # the URL is set when the job is created; only fill it in if missing
        with session() as s:
            other = s.query(Job).filter(Job.user_id == job.user_id, Job.url == url, Job.id != job.id).first()
        if other:
            raise ToolError(f"This posting was already added as job {other.id} ({other.company}, {other.role}). "
                            "Stop and tell the user.")
        fields["url"] = url
    update_job(state, **fields)
    return {
        "source": method,
        "company": posting.company, "role": posting.role, "city": posting.city, "country": posting.country,
        "salary_posted": posting.salary_posted, "years_required": posting.years_required,
        "must_have": posting.must_have, "nice_to_have": posting.nice_to_have,
        "summary": posting.summary,
    }


TOOL = Tool(
    name="scrape_job",
    description="Read the job posting from its careers-page URL (or the pasted text) and extract company, role, "
                "location, posted salary and requirements. Call this first.",
    run=run, args=Args,
)
