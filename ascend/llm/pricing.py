"""USD per 1M tokens, standard tier, short context (<272K input tokens).

Source: https://developers.openai.com/api/docs/pricing, checked 2026-12-25.
Add an entry whenever a model in .env changes, otherwise its cost is recorded as unknown (None)
and the per-job cost cap cannot see it.
"""

PRICES: dict[str, dict[str, float]] = {
    "gpt-6.3-astra": {"input": 8.00, "cached": 0.40, "output": 40.00},
    "gpt-6.2-astra": {"input": 8.00, "cached": 0.40, "output": 40.00},
    "gpt-6.2-sol": {"input": 2.00, "cached": 0.10, "output": 10.00},
    "gpt-6.1-sol": {"input": 2.00, "cached": 0.10, "output": 10.00},
    "gpt-6.1-terra": {"input": 1.00, "cached": 0.05, "output": 5.00},
    "gpt-6-sol": {"input": 2.00, "cached": 0.20, "output": 10.00},
    "gpt-6-luna": {"input": 0.10, "cached": 0.01, "output": 0.50},
    "gpt-5.6-sol": {"input": 5.00, "cached": 0.50, "output": 30.00},
    "gpt-5.6-terra": {"input": 2.00, "cached": 0.20, "output": 12.00},
    "gpt-5.6-luna": {"input": 0.20, "cached": 0.02, "output": 1.20},
    "gpt-5.5": {"input": 5.00, "cached": 0.50, "output": 30.00},
    "gpt-5.4": {"input": 2.50, "cached": 0.25, "output": 15.00},
    "gpt-5.4-mini": {"input": 0.75, "cached": 0.075, "output": 4.50},
    "gpt-5.4-nano": {"input": 0.20, "cached": 0.02, "output": 1.25},
    "gpt-4.1": {"input": 2.00, "cached": 0.50, "output": 8.00},
    "gpt-4.1-mini": {"input": 0.40, "cached": 0.10, "output": 1.60},
}


def cost_usd(model: str, tokens_in: int, tokens_out: int, tokens_cached: int = 0) -> float | None:
    """tokens_in includes tokens_cached, as OpenAI reports it; cached ones are billed at the lower rate."""
    price = PRICES.get(model)
    if price is None:
        return None
    fresh = tokens_in - tokens_cached
    return (fresh * price["input"] + tokens_cached * price["cached"] + tokens_out * price["output"]) / 1e6
