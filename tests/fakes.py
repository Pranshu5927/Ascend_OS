"""A scripted stand-in for the model, so tests are fast, free and repeatable."""

import json

from ascend.llm.client import LLM, Usage


class ScriptedTransport:
    """Returns the queued replies in order and remembers every request."""

    def __init__(self, *replies, tokens=(100, 50)):
        self.replies = list(replies)
        self.requests: list[dict] = []
        self.tokens = tokens

    def __call__(self, model, messages, options):
        self.requests.append({"model": model, "messages": messages, "options": options})
        if not self.replies:
            raise AssertionError("The model was called more times than the test expected")
        reply = self.replies.pop(0)
        if callable(reply):
            reply = reply(model, messages)
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return text, Usage(*self.tokens)


def fake_llm(*replies, recorder=None, tokens=(100, 50)) -> tuple[LLM, ScriptedTransport]:
    transport = ScriptedTransport(*replies, tokens=tokens)
    return LLM(transport=transport, recorder=recorder), transport
