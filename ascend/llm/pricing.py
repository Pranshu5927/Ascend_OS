"""USD per 1M tokens, standard paid-tier list prices.

Add an entry whenever a model in .env changes, otherwise its cost is recorded as unknown (None)
and the per-job cost cap cannot see it. Check prices at https://openai.com/api/pricing/.
"""

PRICES: dict[str, dict[str, float]] = {
    "gpt-5.4-mini": {"input": 0.75, "output": 4.5},  # checked Dec 2026 (Assignment 2)
}


def cost_usd(model: str, tokens_in: int, tokens_out: int) -> float | None:
    price = PRICES.get(model)
    if price is None:
        return None
    return (tokens_in * price["input"] + tokens_out * price["output"]) / 1e6
