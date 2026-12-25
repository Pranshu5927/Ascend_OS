"""Background runs: agent runs execute in worker threads inside the API process.

Every step is written to the database as it happens, so the browser can follow (or replay) a run
by reading those rows. A queue can replace this when the app is hosted.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from ascend.db.models import Job, Run, Status
from ascend.db.session import session

_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="agent")


def submit_job_run(run_id: int) -> None:
    from ascend.agent.job_agent import execute
    _pool.submit(_guard, execute, run_id)


def submit(fn, *args) -> None:
    _pool.submit(_guard, fn, *args)


def _guard(fn, *args):
    try:
        fn(*args)
    except Exception as e:  # never lose a run silently
        run_id = args[0] if args and isinstance(args[0], int) else None
        if run_id:
            with session() as s:
                run = s.get(Run, run_id)
                if run and run.status == "running":
                    run.status, run.error, run.ended_at = "failed", f"{type(e).__name__}: {e}", datetime.now(timezone.utc)
                    s.commit()


def close_orphaned_runs() -> int:
    """Runs left 'running' by a previous process (a restart, a crash) can never finish: close them."""
    with session() as s:
        orphans = s.query(Run).filter_by(status="running").all()
        for run in orphans:
            run.status, run.error, run.ended_at = "failed", "interrupted: the server stopped during the run", \
                datetime.now(timezone.utc)
            if run.job_id and (job := s.get(Job, run.job_id)) and job.status == Status.processing:
                job.status = Status.needs_review
        s.commit()
        return len(orphans)
