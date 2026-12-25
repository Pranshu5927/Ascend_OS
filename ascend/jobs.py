"""Creating jobs: shared by the command line and the API."""

from ascend.db.models import Event, Job
from ascend.db.session import session


class JobInputError(ValueError):
    pass


def create_job(url: str | None = None, jd_text: str | None = None, company: str | None = None,
               role: str | None = None) -> tuple[int, bool]:
    """Returns (job_id, created). A URL that was already added returns the existing job."""
    url = (url or "").strip() or None
    jd_text = (jd_text or "").strip() or None
    if not url and not jd_text:
        raise JobInputError("Give a job URL or paste the JD text.")
    if url and not url.startswith(("http://", "https://")):
        raise JobInputError("The URL must start with http:// or https://.")
    with session() as s:
        if url and (existing := s.query(Job).filter_by(user_id=1, url=url).first()):
            return existing.id, False
        job = Job(url=url, jd_text=jd_text, company=company, role=role)
        s.add(job)
        s.flush()
        s.add(Event(job_id=job.id, kind="system", author="agent",
                    text="Job added from " + ("its URL." if url else "pasted text.")))
        s.commit()
        return job.id, True
