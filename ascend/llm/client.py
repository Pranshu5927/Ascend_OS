"""One way to call a model: ask for JSON, validate it ourselves, retry once with the errors.

Every attempt is passed to a recorder (the run's call log), with tokens, cost and latency.
"""

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Generic, TypeVar

from pydantic import BaseModel, ValidationError

from ascend.llm.pricing import cost_usd

T = TypeVar("T", bound=BaseModel)


@dataclass
class Usage:
    tokens_in: int = 0  # includes tokens_cached
    tokens_out: int = 0
    tokens_cached: int = 0


# (model, messages, options) -> (reply text, usage). Swapped for a fake in tests.
Transport = Callable[[str, list[dict], dict], tuple[str, Usage]]
Recorder = Callable[[dict], None]


class LLMError(Exception):
    def __init__(self, message: str, errors: list[str] | None = None, cost: float | None = 0.0):
        super().__init__(message)
        self.errors = errors or []
        self.cost_usd = cost


@dataclass
class CallResult(Generic[T]):
    data: T
    text: str
    model: str
    usage: Usage
    cost_usd: float | None
    latency_ms: int
    attempts: int
    valid_first_try: bool
    errors_first_try: list[str] = field(default_factory=list)


def openai_transport(api_key: str) -> Transport:
    import openai

    client = openai.OpenAI(api_key=api_key, max_retries=2, timeout=180)  # SDK backs off on 429 / 5xx

    def send(model: str, messages: list[dict], options: dict) -> tuple[str, Usage]:
        kwargs: dict[str, Any] = {"response_format": {"type": "json_object"}}
        if options.get("reasoning_effort"):
            kwargs["reasoning_effort"] = options["reasoning_effort"]
        if options.get("max_tokens"):
            kwargs["max_completion_tokens"] = options["max_tokens"]
        try:
            response = client.chat.completions.create(model=model, messages=messages, **kwargs)
        except openai.APIError as e:
            raise LLMError(f"OpenAI request failed ({type(e).__name__}): {str(e)[:300]}") from e
        u = response.usage
        cached = getattr(getattr(u, "prompt_tokens_details", None), "cached_tokens", 0) or 0
        return (
            response.choices[0].message.content or "",
            Usage(u.prompt_tokens if u else 0, u.completion_tokens if u else 0, cached),
        )

    return send


def parse_json(text: str) -> Any:
    """Parse a reply as JSON, tolerating a ```json fence around it."""
    fenced = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", text, flags=re.S)
    return json.loads(fenced.group(1) if fenced else text)


def describe_errors(error: ValidationError) -> list[str]:
    out = []
    for e in error.errors():
        path = ".".join(str(p) for p in e["loc"]) or "(root)"
        out.append(f"{path}: {e['msg']}")
    return out


def schema_instruction(schema: type[BaseModel]) -> str:
    return (
        "Reply with one JSON object only, no other text. It must match this JSON schema:\n"
        + json.dumps(schema.model_json_schema(), separators=(",", ":"))
    )


class LLM:
    def __init__(self, transport: Transport | None = None, api_key: str = "", recorder: Recorder | None = None):
        if transport is None:
            if not api_key:
                raise LLMError("OPENAI_API_KEY is not set. Add it to .env.")
            transport = openai_transport(api_key)
        self.transport = transport
        self.recorder = recorder

    def with_recorder(self, recorder: Recorder | None) -> "LLM":
        return replace_llm(self, recorder)

    def call_json(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict],
        schema: type[T],
        purpose: str,
        check: Callable[[T], list[str]] | None = None,
        reasoning_effort: str | None = None,
        max_tokens: int | None = None,
    ) -> CallResult[T]:
        """Ask for JSON matching `schema`. `check` adds rules the schema cannot express.

        Retries once, sending the reply and its errors back to the model. Raises LLMError when
        the request fails or the second reply is still invalid.
        """
        convo = [{"role": "system", "content": system + "\n\n" + schema_instruction(schema)}, *messages]
        options = {"reasoning_effort": reasoning_effort, "max_tokens": max_tokens}
        total, cost, latency = Usage(), 0.0, 0
        first_errors: list[str] = []

        for attempt in (1, 2):
            start = time.perf_counter()
            text, usage = self.transport(model, convo, options)
            ms = int((time.perf_counter() - start) * 1000)
            call_cost = cost_usd(model, usage.tokens_in, usage.tokens_out, usage.tokens_cached)
            total = Usage(total.tokens_in + usage.tokens_in, total.tokens_out + usage.tokens_out,
                          total.tokens_cached + usage.tokens_cached)
            cost = None if cost is None or call_cost is None else cost + call_cost
            latency += ms

            data, errors = self._validate(text, schema, check)
            self._record(purpose, model, convo, text, usage, call_cost, ms, attempt, errors)
            if not errors:
                return CallResult(data, text, model, total, cost, latency, attempt, attempt == 1, first_errors)
            if attempt == 1:
                first_errors = errors
                convo = [
                    *convo,
                    {"role": "assistant", "content": text},
                    {"role": "user", "content": "Your reply was rejected:\n- " + "\n- ".join(errors)
                     + "\nReply again with the corrected JSON object only."},
                ]

        raise LLMError(f"{purpose}: reply still invalid after one retry", errors, cost)

    @staticmethod
    def _validate(text: str, schema: type[T], check) -> tuple[T | None, list[str]]:
        try:
            raw = parse_json(text)
        except json.JSONDecodeError as e:
            snippet = text[:80] + ("..." if len(text) > 80 else "")
            return None, [f"not valid JSON ({e.msg} at character {e.pos}); reply began: {snippet!r}"]
        try:
            data = schema.model_validate(raw)
        except ValidationError as e:
            return None, describe_errors(e)
        extra = check(data) if check else []
        return (None, extra) if extra else (data, [])

    def _record(self, purpose, model, messages, text, usage, cost, ms, attempt, errors):
        if self.recorder:
            self.recorder({
                "purpose": purpose, "model": model, "messages": messages, "response": text,
                "tokens_in": usage.tokens_in, "tokens_out": usage.tokens_out,
                "tokens_cached": usage.tokens_cached, "cost_usd": cost,
                "latency_ms": ms, "attempt": attempt, "valid": not errors, "errors": errors,
            })


def replace_llm(llm: LLM, recorder: Recorder | None) -> LLM:
    clone = LLM.__new__(LLM)
    clone.transport, clone.recorder = llm.transport, recorder
    return clone
