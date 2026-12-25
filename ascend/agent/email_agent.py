"""The email agent behind the Refresh button: the same loop as the job agent, with its own tools."""

from collections.abc import Callable
from pathlib import Path

from ascend.agent.loop import AgentSpec, RunResult, run_agent
from ascend.agent.state import RunState
from ascend.agent.trace import Tracer, start_run
from ascend.config import Settings, get_settings
from ascend.db.models import Run
from ascend.db.session import session
from ascend.gmail.sync import mark_processed
from ascend.llm.client import LLM
from ascend.tools import email_tools
from ascend.tools.registry import Registry

INSTRUCTIONS = (Path(__file__).parent / "prompts" / "email_agent.md").read_text(encoding="utf-8")
GOAL = "Check new emails since the last refresh and update the status of the applications they are about."


def can_finish(state: RunState) -> str | None:
    if not state.attempts.get("list_new_emails"):
        return "call list_new_emails first."
    unseen = [i for i in state.artifacts.get("emails", {}) if i not in state.artifacts.get("candidates", {})]
    if unseen:
        return f"these emails were not looked at: {', '.join(unseen[:5])}. Call find_application for each."
    return None


def spec(settings: Settings) -> AgentSpec:
    return AgentSpec(name="email", instructions=INSTRUCTIONS,
                     registry=Registry([email_tools.LIST, email_tools.FIND, email_tools.UPDATE]),
                     model=settings.orchestrator_model, can_finish=can_finish)


def prepare() -> int:
    return start_run("email", GOAL)


def execute(run_id: int, gmail=None, settings: Settings | None = None, llm: LLM | None = None,
            listener: Callable[[dict], None] | None = None) -> RunResult:
    settings = settings or get_settings()
    tracer = Tracer(run_id, settings.storage_dir / "runs", listener)
    state = RunState(run_id=run_id, settings=settings, llm=llm or LLM(api_key=settings.openai_api_key))
    state.llm = state.llm.with_recorder(tracer.recorder(state))
    if gmail is None:
        from ascend.gmail.auth import GmailNotConnected, credentials
        from ascend.gmail.client import Gmail
        try:
            gmail = Gmail(credentials())
        except GmailNotConnected as e:
            tracer.step("error", {"message": str(e)})
            tracer.finish("failed", str(e))
            return RunResult("failed", None, tracer.seq)
    state.artifacts["gmail"] = gmail
    try:
        result = run_agent(spec(settings), GOAL, state, tracer)
    except Exception as e:
        tracer.step("error", {"message": f"{type(e).__name__}: {e}"})
        tracer.finish("failed", f"{type(e).__name__}: {e}")
        result = RunResult("failed", None, tracer.seq)

    if info := state.artifacts.get("sync_info"):
        results = state.artifacts.get("email_results", {})
        looked_at = [i for i in state.artifacts.get("candidates", {}) if i not in results]
        if result.status == "done":
            mark_processed(results, looked_at + info["ignored_ids"], info["next_history_id"])
        else:  # keep unhandled emails for the next refresh; only record what was applied
            mark_processed(results, info["ignored_ids"], None)
    return result


def run_refresh(**kwargs) -> tuple[int, RunResult]:
    run_id = prepare()
    return run_id, execute(run_id, **kwargs)
