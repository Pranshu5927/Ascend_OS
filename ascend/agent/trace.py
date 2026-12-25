"""Write every step and every model call of a run to the database and to a JSONL file.

The API streams steps by reading new rows, so a page reload simply replays the run.
"""

import json
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ascend.agent.state import RunState
from ascend.db.models import LLMCall, Run, RunStep
from ascend.db.session import session


def start_run(kind: str, goal: str, job_id: int | None = None) -> int:
    with session() as s:
        run = Run(kind=kind, goal=goal, job_id=job_id)
        s.add(run)
        s.commit()
        return run.id


class Tracer:
    def __init__(self, run_id: int, log_dir: Path, listener: Callable[[dict], None] | None = None):
        self.run_id = run_id
        self.listener = listener  # e.g. the CLI printing steps as they happen
        self.seq = 0
        log_dir.mkdir(parents=True, exist_ok=True)
        self.path = log_dir / f"run-{run_id}.jsonl"

    def _jsonl(self, record: dict) -> None:
        record = {"at": datetime.now(timezone.utc).isoformat(), **record}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, default=str, ensure_ascii=False) + "\n")

    def step(self, type_: str, content: dict, tool: str | None = None,
             latency_ms: int | None = None, cost: float | None = None) -> int:
        self.seq += 1
        content = json.loads(json.dumps(content, default=str))
        with session() as s:
            s.add(RunStep(run_id=self.run_id, seq=self.seq, type=type_, tool=tool, content=content,
                          latency_ms=latency_ms, cost_usd=cost))
            run = s.get(Run, self.run_id)
            run.steps = self.seq
            s.commit()
        record = {"kind": "step", "seq": self.seq, "type": type_, "tool": tool, "content": content,
                  "latency_ms": latency_ms, "cost_usd": cost}
        self._jsonl(record)
        if self.listener:
            self.listener(record)
        return self.seq

    def recorder(self, state: RunState):
        """A recorder for LLM.with_recorder: logs each model call and adds its cost to the run."""

        def record(call: dict[str, Any]) -> None:
            state.add_cost(call["cost_usd"])
            with session() as s:
                s.add(LLMCall(run_id=self.run_id, step_seq=self.seq, **call))
                run = s.get(Run, self.run_id)
                run.tokens_in += call["tokens_in"]
                run.tokens_out += call["tokens_out"]
                run.cost_usd = state.cost_usd
                run.cost_unknown = state.cost_unknown
                s.commit()
            self._jsonl({"kind": "llm_call", "seq": self.seq, **call})

        return record

    def finish(self, status: str, error: str | None = None) -> None:
        with session() as s:
            run = s.get(Run, self.run_id)
            run.status = status
            run.error = error
            run.ended_at = datetime.now(timezone.utc)
            s.commit()
        self._jsonl({"kind": "end", "status": status, "error": error})
