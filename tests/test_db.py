from sqlalchemy.orm import Session

from ascend.db.models import Event, Job, ResumeVersion, Run, RunStep, Status
from ascend.db.session import init_db


def test_tables_and_relationships(tmp_path):
    engine = init_db(f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    with Session(engine) as s:
        job = Job(url="https://example.com/job/1", company="Acme", role="DS")
        job.resumes.append(ResumeVersion(version=1, resume={"name": "x"}))
        job.events.append(Event(kind="note", text="hello"))
        run = Run(kind="job", job=job)
        run.trace.append(RunStep(seq=1, type="thought", content={"text": "start"}))
        s.add_all([job, run])
        s.commit()

        loaded = s.get(Job, job.id)
        assert loaded.user_id == 1 and loaded.status == Status.processing
        assert loaded.resumes[0].version == 1 and loaded.events[0].text == "hello"
        assert loaded.runs[0].trace[0].content == {"text": "start"}
