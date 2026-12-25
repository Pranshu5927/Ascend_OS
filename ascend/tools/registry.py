"""Tools: a name, a description, an argument schema, preconditions and a handler.

Every failure becomes a message the agent can act on, never an exception that ends the run.
"""

import json
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from ascend.agent.state import RunState
from ascend.llm.client import LLMError, describe_errors


class NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ToolError(Exception):
    """Raised by a tool for an expected failure. The message is shown to the agent: say what to do next."""


@dataclass
class Tool:
    name: str
    description: str
    run: Callable[[Any, RunState], dict]
    args: type[BaseModel] = NoArgs
    # Returns None when the tool may run, otherwise the reason it may not and what to do instead.
    requires: Callable[[RunState, Any], str | None] | None = None


@dataclass
class Outcome:
    ok: bool
    result: dict
    kind: str  # ok | unknown_tool | bad_args | refused | failed | crashed


def _signature(schema: type[BaseModel]) -> str:
    props = schema.model_json_schema().get("properties", {})
    required = set(schema.model_json_schema().get("required", []))
    parts = []
    for name, spec in props.items():
        kind = spec.get("type") or "/".join(s.get("type", "?") for s in spec.get("anyOf", []))
        desc = f" - {spec['description']}" if spec.get("description") else ""
        parts.append(f"    {name}: {kind}{'' if name in required else ' (optional)'}{desc}")
    return "\n".join(parts) or "    (no arguments)"


class Registry:
    def __init__(self, tools: list[Tool]):
        self.tools = {t.name: t for t in tools}

    def catalogue(self) -> str:
        return "\n\n".join(
            f"- {t.name}: {t.description}\n  args:\n{_signature(t.args)}" for t in self.tools.values()
        )

    def execute(self, name: str, raw_args: dict, state: RunState) -> Outcome:
        tool = self.tools.get(name)
        if tool is None:
            return Outcome(False, {"error": f"Unknown tool '{name}'. Available tools: {', '.join(self.tools)}."},
                           "unknown_tool")
        try:
            args = tool.args.model_validate(raw_args or {})
        except ValidationError as e:
            return Outcome(False, {
                "error": f"Invalid arguments for {name}: " + "; ".join(describe_errors(e)),
                "expected": _signature(tool.args).strip(),
            }, "bad_args")

        if tool.requires and (reason := tool.requires(state, args)):
            return Outcome(False, {"error": f"{name}: refused. {reason}"}, "refused")

        state.attempts[name] += 1
        try:
            result = tool.run(args, state)
        except ToolError as e:
            return Outcome(False, {"error": f"{name} failed: {e}"}, "failed")
        except LLMError as e:  # its cost was already counted by the call recorder
            detail = f" Problems: {'; '.join(e.errors[:5])}" if e.errors else ""
            return Outcome(False, {"error": f"{name} failed: the model's reply was unusable ({e}).{detail} "
                                            "You may call it again once."}, "failed")
        except Exception as e:  # a bug in our code: keep the run alive, but report it
            tb = traceback.format_exc(limit=3)
            return Outcome(False, {"error": f"{name} crashed: {type(e).__name__}: {e}", "trace": tb}, "crashed")

        state.calls[name] += 1
        json.dumps(result, default=str)  # results must be serialisable for the log
        return Outcome(True, result, "ok")
