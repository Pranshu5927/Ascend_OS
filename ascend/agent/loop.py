"""The agent loop, written by hand.

Every model call carries the whole history: goal, reply, tool call, tool result, reply, ...
"""

import json
from collections.abc import Callable
from dataclasses import dataclass

from ascend.agent.protocol import PROTOCOL, Step
from ascend.agent.state import RunState
from ascend.agent.trace import Tracer
from ascend.llm.client import LLMError
from ascend.tools.registry import Registry

MAX_RESULT_CHARS = 6000
MAX_BAD_REPLIES = 3


@dataclass
class AgentSpec:
    name: str
    instructions: str
    registry: Registry
    model: str
    # Returns None when the agent may finish, otherwise what is still missing.
    can_finish: Callable[[RunState], str | None] | None = None
    # Called when a limit stops the run early, to save whatever exists.
    on_stop: Callable[[RunState, str], None] | None = None


@dataclass
class RunResult:
    status: str  # done | stopped | failed
    answer: str | None
    steps: int


def system_prompt(spec: AgentSpec) -> str:
    return f"{spec.instructions}\n\n{PROTOCOL}\n\nTools:\n\n{spec.registry.catalogue()}"


def compact(result: dict) -> str:
    text = json.dumps(result, default=str, ensure_ascii=False)
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + f"... [cut: {len(text) - MAX_RESULT_CHARS} more characters]"
    return text


def _limit_hit(state: RunState, turn: int) -> str | None:
    s = state.settings
    if turn > s.max_steps:
        return f"step limit ({s.max_steps}) reached"
    if state.cost_usd >= s.max_cost_usd:
        return f"cost limit (${s.max_cost_usd:.2f}) reached"
    if state.elapsed() >= s.max_run_seconds:
        return f"time limit ({s.max_run_seconds} s) reached"
    return None


def run_agent(spec: AgentSpec, goal: str, state: RunState, tracer: Tracer) -> RunResult:
    llm = state.llm
    system = system_prompt(spec)
    messages: list[dict] = [{"role": "user", "content": goal}]
    bad_replies = 0
    turn = 0

    def stop(reason: str) -> RunResult:
        tracer.step("error", {"message": f"Stopped: {reason}."})
        if spec.on_stop:
            try:
                spec.on_stop(state, reason)
            except Exception as e:
                tracer.step("error", {"message": f"Saving after the stop failed: {type(e).__name__}: {e}"})
        tracer.finish("stopped", reason)
        return RunResult("stopped", None, tracer.seq)

    while True:
        turn += 1
        if reason := _limit_hit(state, turn):
            return stop(reason)

        try:
            reply = llm.call_json(model=spec.model, system=system, messages=messages, schema=Step,
                                  purpose=f"{spec.name}:step")
        except LLMError as e:
            if not e.errors:  # the request itself failed, after the SDK's own retries
                tracer.step("error", {"message": str(e)})
                tracer.finish("failed", str(e))
                return RunResult("failed", None, tracer.seq)
            bad_replies += 1
            tracer.step("error", {"message": "The model's step was not valid JSON for the step format.",
                                  "errors": e.errors})
            if bad_replies >= MAX_BAD_REPLIES:
                tracer.finish("failed", "too many invalid steps")
                return RunResult("failed", None, tracer.seq)
            messages.append({"role": "user", "content": "Your last reply was not a valid step: "
                             + "; ".join(e.errors) + ". Reply with one valid step object."})
            continue

        bad_replies = 0
        step = reply.data
        messages.append({"role": "assistant", "content": reply.text})
        tracer.step("thought", {"text": step.thought}, latency_ms=reply.latency_ms, cost=reply.cost_usd)

        if step.action == "final":
            missing = spec.can_finish(state) if spec.can_finish else None
            if missing:
                note = {"error": f"Cannot finish yet: {missing}"}
                tracer.step("tool_result", note, tool="(finish)")
                messages.append({"role": "user", "content": "TOOL_RESULT (finish) " + compact(note)})
                continue
            tracer.step("final", {"answer": step.answer})
            tracer.finish("done")
            return RunResult("done", step.answer, tracer.seq)

        tracer.step("tool_call", {"args": step.args}, tool=step.tool)
        outcome = spec.registry.execute(step.tool, step.args, state)
        tracer.step("tool_result", {"ok": outcome.ok, "kind": outcome.kind, **outcome.result}, tool=step.tool)
        visible = {k: v for k, v in outcome.result.items() if k != "trace"}
        messages.append({"role": "user", "content": f"TOOL_RESULT {step.tool} " + compact(visible)})
