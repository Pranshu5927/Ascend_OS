import pytest
from pydantic import BaseModel, Field

from ascend.llm.client import LLMError, parse_json
from ascend.llm.pricing import cost_usd
from tests.fakes import fake_llm


class Answer(BaseModel):
    score: int = Field(ge=1, le=10)
    reason: str


def ask(llm, check=None, model="gpt-5.4-mini"):
    return llm.call_json(model=model, system="Rate it.", schema=Answer, purpose="test",
                         messages=[{"role": "user", "content": "x"}], check=check)


def test_valid_first_try():
    llm, t = fake_llm({"score": 7, "reason": "ok"})
    r = ask(llm)
    assert r.data.score == 7 and r.attempts == 1 and r.valid_first_try
    assert "JSON schema" in t.requests[0]["messages"][0]["content"]


def test_retry_sends_errors_back_and_recovers():
    llm, t = fake_llm({"score": 11, "reason": "too high"}, {"score": 9, "reason": "fixed"})
    r = ask(llm)
    assert r.data.score == 9 and r.attempts == 2 and not r.valid_first_try
    assert any("score" in e for e in r.errors_first_try)
    retry = t.requests[1]["messages"]
    assert retry[-2]["role"] == "assistant" and "rejected" in retry[-1]["content"]


def test_fenced_and_broken_json():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    llm, _ = fake_llm('{ "', '{"score": 5, "reason": "cut off before"}')
    assert ask(llm).data.score == 5


def test_custom_check_is_enforced():
    def no_short_reasons(a: Answer):
        return ["reason: too short"] if len(a.reason) < 5 else []

    llm, _ = fake_llm({"score": 5, "reason": "ok"}, {"score": 5, "reason": "ok"})
    with pytest.raises(LLMError) as e:
        ask(llm, check=no_short_reasons)
    assert e.value.errors == ["reason: too short"]


def test_cost_and_recorder():
    calls = []
    llm, _ = fake_llm({"score": 11, "reason": "x"}, {"score": 3, "reason": "x"},
                      recorder=calls.append, tokens=(1_000_000, 0))
    r = ask(llm)
    assert r.cost_usd == pytest.approx(2 * 0.75)
    assert [c["valid"] for c in calls] == [False, True]
    assert calls[0]["errors"] and calls[1]["attempt"] == 2


def test_cached_tokens_are_billed_at_the_cached_rate():
    full = cost_usd("gpt-5.4-mini", 1_000_000, 0)
    cached = cost_usd("gpt-5.4-mini", 1_000_000, 0, tokens_cached=1_000_000)
    assert full == pytest.approx(0.75) and cached == pytest.approx(0.075)


def test_unknown_price_is_none_not_zero():
    assert cost_usd("no-such-model", 10, 10) is None
    llm, _ = fake_llm({"score": 3, "reason": "x"})
    assert ask(llm, model="no-such-model").cost_usd is None


def test_with_recorder_keeps_transport():
    calls = []
    llm, t = fake_llm({"score": 3, "reason": "x"})
    ask(llm.with_recorder(calls.append))
    assert len(calls) == 1 and len(t.requests) == 1
