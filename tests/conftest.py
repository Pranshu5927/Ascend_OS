from pathlib import Path

import pytest

from ascend.agent.state import RunState
from ascend.agent.trace import Tracer, start_run
from ascend.config import Settings
from ascend.db.models import Job
from ascend.db.session import init_db, session
from ascend.profile import load_profile
from tests.fakes import fake_llm

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def example_profile():
    return load_profile(ROOT / "data" / "profile.example.json")


@pytest.fixture
def make_state(tmp_path, example_profile):
    """make_state(*model_replies, **job_fields) -> (state, transport), with a job row and a run."""
    init_db(f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    settings = Settings(storage_dir=tmp_path, openai_api_key="", tavily_api_key="")

    def make(*replies, **job_fields):
        with session() as s:
            job = Job(**job_fields)
            s.add(job)
            s.commit()
            job_id = job.id
        run_id = start_run("job", "test", job_id)
        llm, transport = fake_llm(*replies)
        state = RunState(run_id=run_id, settings=settings, llm=llm, job_id=job_id)
        state.llm = llm.with_recorder(Tracer(run_id, tmp_path / "runs").recorder(state))
        state.artifacts["profile"] = example_profile
        return state, transport

    return make
