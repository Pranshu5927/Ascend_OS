import json

import pytest
from pydantic import BaseModel, Field

from ascend.agent.loop import AgentSpec, run_agent
from ascend.agent.state import RunState
from ascend.agent.trace import Tracer, start_run
from ascend.config import Settings
from ascend.db.models import LLMCall, Run
from ascend.db.session import init_db, session
from ascend.tools.registry import Registry, Tool, ToolError
from tests.fakes import fake_llm


class AddArgs(BaseModel):
    a: int = Field(description="first number")
    b: int


class VersionArgs(BaseModel):
    version: int


def _add(args, state):
    state.artifacts["sum"] = args.a + args.b
    return {"sum": args.a + args.b}


def _validate(args, state):
    state.artifacts["validated"] = args.version
    return {"passed": True}


def _render(args, state):
    return {"pages": 1}


def _explode(args, state):
    raise RuntimeError("bug")


def _fail(args, state):
    raise ToolError("site needs a login; ask the user to paste the text")


TOOLS = Registry([
    Tool("add", "Add two numbers.", _add, AddArgs),
    Tool("validate", "Validate a version.", _validate, VersionArgs),
    Tool("render", "Render a validated version.", _render, VersionArgs,
         requires=lambda s, a: None if s.artifacts.get("validated") == a.version
         else f"version {a.version} has not passed validation. Call validate first."),
    Tool("explode", "Always crashes.", _explode),
    Tool("fail", "Always fails.", _fail),
])


def tool(name, args=None, thought="next"):
    return {"thought": thought, "action": "tool", "tool": name, "args": args or {}}


def final(answer="done"):
    return {"thought": "finished", "action": "final", "answer": answer}


@pytest.fixture
def make_run(tmp_path):
    init_db(f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    settings = Settings(storage_dir=tmp_path, max_steps=10, openai_api_key="")

    def make(*replies, spec_kwargs=None, settings_kwargs=None):
        s = settings.model_copy(update=settings_kwargs or {})
        llm, transport = fake_llm(*replies)
        run_id = start_run("job", "test goal")
        tracer = Tracer(run_id, tmp_path / "runs")
        state = RunState(run_id=run_id, settings=s, llm=llm)
        state.llm = llm.with_recorder(tracer.recorder(state))
        spec = AgentSpec("test", "You are a test agent.", TOOLS, "gpt-5.4-mini", **(spec_kwargs or {}))
        result = run_agent(spec, "Add 2 and 3, then finish.", state, tracer)
        with session() as db:
            steps = [(st.type, st.tool, st.content) for st in db.get(Run, run_id).trace]
        return result, steps, transport, state, run_id

    return make


def test_history_grows_and_trace_is_complete(make_run):
    result, steps, transport, state, run_id = make_run(tool("add", {"a": 2, "b": 3}), final("5"))
    assert result.status == "done" and result.answer == "5"
    assert [t for t, _, _ in steps] == ["thought", "tool_call", "tool_result", "thought", "final"]
    second = transport.requests[1]["messages"]
    assert second[1]["content"].startswith("Add 2 and 3")
    assert second[2]["role"] == "assistant" and json.loads(second[2]["content"])["tool"] == "add"
    assert second[3]["content"] == 'TOOL_RESULT add {"sum": 5}'
    with session() as db:
        run = db.get(Run, run_id)
        assert run.status == "done" and run.tokens_in == 200
        assert run.cost_usd == pytest.approx(state.cost_usd) and run.cost_usd > 0
        assert db.query(LLMCall).filter_by(run_id=run_id).count() == 2


def test_helpful_errors_let_the_agent_recover(make_run):
    result, steps, transport, *_ = make_run(
        tool("multiply", {"a": 1}),
        tool("add", {"a": "two", "b": 3}),
        tool("render", {"version": 1}),
        tool("validate", {"version": 1}),
        tool("render", {"version": 1}),
        final(),
    )
    results = [c for t, _, c in steps if t == "tool_result"]
    assert results[0]["kind"] == "unknown_tool" and "Available tools: add" in results[0]["error"]
    assert results[1]["kind"] == "bad_args" and "Invalid arguments for add: a:" in results[1]["error"]
    assert "a: integer - first number" in results[1]["expected"]
    assert results[2]["kind"] == "refused" and "Call validate first" in results[2]["error"]
    assert results[4] == {"ok": True, "kind": "ok", "pages": 1}
    assert result.status == "done"
    assert "refused" in transport.requests[3]["messages"][-1]["content"]


def test_tool_failures_and_crashes_do_not_end_the_run(make_run):
    result, steps, transport, *_ = make_run(tool("fail"), tool("explode"), final())
    results = [c for t, _, c in steps if t == "tool_result"]
    assert results[0]["kind"] == "failed" and "paste the text" in results[0]["error"]
    assert results[1]["kind"] == "crashed" and "RuntimeError: bug" in results[1]["error"]
    assert "trace" not in transport.requests[2]["messages"][-1]["content"]  # tracebacks stay in the log
    assert result.status == "done"


def test_cannot_finish_until_required_work_is_done(make_run):
    spec = {"can_finish": lambda s: None if "sum" in s.artifacts else "call add first"}
    result, steps, *_ = make_run(final("too early"), tool("add", {"a": 1, "b": 1}), final("2"), spec_kwargs=spec)
    assert result.answer == "2"
    assert any(c.get("error") == "Cannot finish yet: call add first" for _, _, c in steps)


def test_step_limit_stops_and_saves(make_run):
    saved = []
    spec = {"on_stop": lambda s, reason: saved.append(reason)}
    loop = [tool("add", {"a": 1, "b": 1})] * 3
    result, steps, *_ = make_run(*loop, spec_kwargs=spec, settings_kwargs={"max_steps": 3})
    assert result.status == "stopped" and saved == ["step limit (3) reached"]


def test_cost_limit(make_run):
    result, *_ = make_run(tool("add", {"a": 1, "b": 1}), settings_kwargs={"max_cost_usd": 0.0001})
    assert result.status == "stopped"


def test_repeated_invalid_steps_fail_the_run(make_run):
    result, steps, *_ = make_run(*(["not json"] * 6))
    assert result.status == "failed"
    assert [t for t, _, _ in steps].count("error") == 3
