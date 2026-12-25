"""The API: FastAPI app, CORS for the local dashboard, health.

    .venv/Scripts/python -m uvicorn ascend.api.main:app --reload --port 8000
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from ascend.api import email, jobs, runner, runs
from ascend.api.schemas import Health
from ascend.config import get_settings
from ascend.db.session import init_db, session


def start_job_run(job_id: int) -> int:
    from ascend.agent.job_agent import prepare
    run_id = prepare(job_id)
    runner.submit_job_run(run_id)
    return run_id


def create_app(start_job=start_job_run, start_email=None, db_url: str | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db(db_url)
        runner.close_orphaned_runs()
        yield

    app = FastAPI(title="Ascend OS", version="0.1.0", lifespan=lifespan)
    app.state.start_job_run = start_job
    app.state.start_email_run = start_email or email.start_email_run
    app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins, allow_methods=["*"],
                       allow_headers=["*"])
    app.include_router(jobs.router)
    app.include_router(runs.router)
    app.include_router(email.router)

    @app.get("/health", response_model=Health, tags=["health"])
    def health() -> Health:
        from ascend.render import RenderError, find_tectonic
        s = get_settings()
        try:
            with session() as db:
                db.execute(text("SELECT 1"))
            database = True
        except Exception:
            database = False
        try:
            find_tectonic()
            tectonic = True
        except RenderError:
            tectonic = False
        gmail = (s.storage_dir / "gmail_token.json").exists()
        return Health(ok=database and tectonic and bool(s.openai_api_key), database=database, tectonic=tectonic,
                      openai_key=bool(s.openai_api_key), tavily_key=bool(s.tavily_api_key), gmail_connected=gmail)

    return app


app = create_app()
