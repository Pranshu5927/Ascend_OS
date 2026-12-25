"""What a run knows so far. Tools read and write it; preconditions are checked against it."""

import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from ascend.config import Settings
from ascend.llm.client import LLM


@dataclass
class RunState:
    run_id: int
    settings: Settings
    llm: LLM
    job_id: int | None = None
    # Named results, such as "job", "match", "profile_rating". Large items live here, not in
    # the orchestrator's messages; tools return short summaries that refer to them.
    artifacts: dict[str, Any] = field(default_factory=dict)
    # Resume versions by number: {"resume": Resume, "validation": ..., "pdf": ..., "check": ..., "grades": ...}
    versions: dict[int, dict[str, Any]] = field(default_factory=dict)
    calls: Counter = field(default_factory=Counter)  # successful tool calls by name
    attempts: Counter = field(default_factory=Counter)  # tool calls that passed their preconditions and ran
    cost_usd: float = 0.0
    cost_unknown: bool = False
    started: float = field(default_factory=time.monotonic)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def elapsed(self) -> float:
        return time.monotonic() - self.started

    def add_cost(self, cost: float | None) -> None:
        with self._lock:  # graders run in parallel threads
            if cost is None:
                self.cost_unknown = True
            else:
                self.cost_usd += cost
