"""Email endpoints: start a refresh (the email agent), and whether Gmail is connected."""

from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ascend.api import runner
from ascend.api.schemas import RunStarted
from ascend.config import get_settings
from ascend.db.models import EmailSync, Run
from ascend.db.session import session

router = APIRouter(prefix="/email", tags=["email"])


class EmailStatus(BaseModel):
    connected: bool
    last_synced_at: datetime | None
    running_run_id: int | None
    how_to_connect: str | None


def start_email_run() -> int:
    from ascend.agent.email_agent import execute, prepare
    if not get_settings().gmail_token_file.exists():
        raise HTTPException(409, "Gmail is not connected. Run: python -m ascend.gmail.auth")
    run_id = prepare()
    runner.submit(execute, run_id)
    return run_id


def _running() -> int | None:
    with session() as s:
        run = s.query(Run).filter_by(kind="email", status="running").order_by(Run.id.desc()).first()
        return run.id if run else None


@router.post("/refresh", response_model=RunStarted)
def refresh(request: Request) -> RunStarted:
    if (running := _running()) is not None:
        return RunStarted(run_id=running)  # one refresh at a time: follow the one already going
    return RunStarted(run_id=request.app.state.start_email_run())


@router.get("/status", response_model=EmailStatus)
def status() -> EmailStatus:
    s = get_settings()
    connected = s.gmail_token_file.exists()
    with session() as db:
        sync = db.query(EmailSync).filter_by(user_id=1).one_or_none()
    return EmailStatus(connected=connected, last_synced_at=sync.last_synced_at if sync else None,
                       running_run_id=_running(),
                       how_to_connect=None if connected else "Run: python -m ascend.gmail.auth")
