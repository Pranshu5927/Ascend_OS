import pytest
from fastapi.testclient import TestClient

from ascend.agent import job_agent
from ascend.agent.trace import Tracer
from ascend.api.main import create_app
from ascend.db.models import Job, Run
from ascend.db.session import session
from ascend.llm.client import LLM
from tests.fakes import ScriptedTransport
from tests.test_job_agent import Router, agent_env, step  # noqa: F401  (agent_env is a fixture)
from tests.test_tools_resume import draft

FULL_RUN = [step("scrape_job"), step("match_skills"), step("rate_profile"), step("goal_fit"),
            step("research_salary"), step("tailor_resume"), step("validate_resume", {"version": 1}),
            step("render_pdf", {"version": 1}), step("check_pdf", {"version": 1}),
            step("grade_resume", {"version": 1}), step("save_card"), step(answer="Saved.")]


@pytest.fixture
def client(agent_env, tmp_path):
    """An app whose job runs execute right away (no thread), with a scripted model."""
    settings = agent_env.settings

    def start(job_id):
        run_id = job_agent.prepare(job_id)
        llm = LLM(transport=ScriptedTransport(*[Router(FULL_RUN, [draft()])] * 200))
        job_agent.execute(run_id, settings=settings, llm=llm)
        return run_id

    app = create_app(start_job=start, start_email=lambda: 999, db_url=f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    with TestClient(app) as c:
        yield c


def test_add_job_runs_the_agent_and_fills_the_card(client):
    r = client.post("/jobs", json={"jd_text": "Data Scientist at Acme Pay..."})
    assert r.status_code == 200, r.text
    job_id, run_id = r.json()["job_id"], r.json()["run_id"]

    cards = client.get("/jobs").json()
    assert len(cards) == 1
    c = cards[0]
    assert c["company"] == "Acme Pay" and c["status"] == "drafted" and c["best_version"] == 1
    assert c["recommendation"] and c["profile_median"] == 7.5 and c["latest_run"]["status"] == "done"

    detail = client.get(f"/jobs/{job_id}").json()
    assert detail["resumes"][0]["has_pdf"] and detail["resumes"][0]["has_preview"]
    assert detail["analysis"]["coverage"] == 1.0 and detail["posting"]["company"] == "Acme Pay"
    assert [e["kind"] for e in detail["events"]] == ["system", "system"]

    pdf = client.get(f"/jobs/{job_id}/resumes/1.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get(f"/jobs/{job_id}/resumes/1.png").headers["content-type"] == "image/png"
    assert client.get(f"/jobs/{job_id}/resumes/7.pdf").status_code == 404

    run = client.get(f"/runs/{run_id}").json()
    assert run["status"] == "done" and run["trace"][0]["type"] == "thought"


def test_duplicate_url_and_bad_input(client):
    assert client.post("/jobs", json={}).status_code == 422
    assert client.post("/jobs", json={"url": "file:///etc/passwd"}).status_code == 422
    with session() as s:
        s.add(Job(url="https://careers.example.com/1", company="Old"))
        s.commit()
    r = client.post("/jobs", json={"url": "https://careers.example.com/1"}).json()
    assert r["created"] is False and r["run_id"] is None


def test_status_edits_notes_and_submission(client):
    job_id = client.post("/jobs", json={"jd_text": "Data Scientist at Acme Pay..."}).json()["job_id"]
    r = client.patch(f"/jobs/{job_id}", json={"status": "applied"})
    assert r.json()["status"] == "applied" and r.json()["applied_at"]
    assert client.patch(f"/jobs/{job_id}", json={"status": "processing"}).status_code == 422
    assert client.post(f"/jobs/{job_id}/events", json={"text": "Referred by a friend."}).status_code == 200
    assert client.post(f"/jobs/{job_id}/resumes/1/submit").json()["is_submitted"]
    events = client.get(f"/jobs/{job_id}").json()["events"]
    assert [e["kind"] for e in events][-3:] == ["status_change", "note", "system"]
    assert client.get("/jobs?status=applied").json()[0]["id"] == job_id
    assert client.get("/jobs?status=rejected").json() == []
    assert client.get("/jobs/999").status_code == 404


def parse_sse(text):
    events = []
    for block in text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line and not line.startswith(":"))
        if fields:
            events.append(fields)
    return events


def test_event_stream_replays_and_resumes(client, tmp_path):
    with session() as s:
        job = Job(company="X")
        s.add(job)
        s.commit()
        run = Run(kind="job", goal="g", job_id=job.id)
        s.add(run)
        s.commit()
        run_id = run.id
    tracer = Tracer(run_id, tmp_path / "runs")
    for i in range(3):
        tracer.step("thought", {"text": f"t{i}"})
    tracer.finish("done")

    events = parse_sse(client.get(f"/runs/{run_id}/events").text)
    steps = [e for e in events if e["event"] == "step"]
    assert [e["id"] for e in steps] == ["1", "2", "3"] and events[-1]["event"] == "end"
    resumed = parse_sse(client.get(f"/runs/{run_id}/events", headers={"Last-Event-ID": "2"}).text)
    assert [e["id"] for e in resumed if e["event"] == "step"] == ["3"]
    assert client.get("/runs/999/events").status_code == 404


def test_refresh_and_health(client):
    assert client.post("/email/refresh").json() == {"run_id": 999}
    status = client.get("/email/status").json()
    assert "connected" in status
    health = client.get("/health").json()
    assert health["database"] and health["tectonic"]
