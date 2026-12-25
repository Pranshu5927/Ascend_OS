"""Run endpoints: a run's summary and trace, and a live stream of its steps (server-sent events)."""

import asyncio
import json

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import StreamingResponse

from ascend.api.schemas import RunDetail, StepOut
from ascend.db.models import Run, RunStep
from ascend.db.session import session

router = APIRouter(prefix="/runs", tags=["runs"])

POLL_S = 0.5
HEARTBEAT_S = 15


@router.get("/{run_id}", response_model=RunDetail)
def get_run(run_id: int) -> RunDetail:
    with session() as s:
        run = s.get(Run, run_id)
        if run is None:
            raise HTTPException(404, f"No run {run_id}.")
        out = RunDetail.model_validate(run)
        return out


def _new_steps(run_id: int, after: int) -> tuple[list[dict], dict]:
    with session() as s:
        rows = s.query(RunStep).filter(RunStep.run_id == run_id, RunStep.seq > after).order_by(RunStep.seq).all()
        run = s.get(Run, run_id)
        summary = {"status": run.status, "steps": run.steps, "cost_usd": run.cost_usd, "error": run.error,
                   "job_id": run.job_id}
        return [json.loads(StepOut.model_validate(r).model_dump_json()) for r in rows], summary


def sse(event: str, data: dict, event_id: int | None = None) -> str:
    head = f"id: {event_id}\n" if event_id is not None else ""
    return f"{head}event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("/{run_id}/events")
async def stream(run_id: int, request: Request, last_event_id: int | None = Header(None),
                 after: int | None = None):
    """Steps as they happen. Reconnecting with Last-Event-ID (EventSource does it) resumes after that step."""
    with session() as s:
        if s.get(Run, run_id) is None:
            raise HTTPException(404, f"No run {run_id}.")
    cursor = last_event_id if last_event_id is not None else (after or 0)

    async def events():
        nonlocal cursor
        idle = 0.0
        while True:
            if await request.is_disconnected():
                return
            steps, summary = await asyncio.to_thread(_new_steps, run_id, cursor)
            for step in steps:
                cursor = step["seq"]
                yield sse("step", step, cursor)
            if steps:
                yield sse("run", summary)
                idle = 0.0
            if summary["status"] != "running" and not steps:
                yield sse("end", summary)
                return
            await asyncio.sleep(POLL_S)
            idle += POLL_S
            if idle >= HEARTBEAT_S:
                yield ": keep-alive\n\n"
                idle = 0.0

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
