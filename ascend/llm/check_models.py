"""List the GPT models this API key can use, and try a small JSON call on chosen ones.

    python -m ascend.llm.check_models                 # list models
    python -m ascend.llm.check_models gpt-5.4 gpt-5.4-mini   # also test these
"""

import sys

from pydantic import BaseModel

from ascend.config import get_settings
from ascend.llm.client import LLM, LLMError
from ascend.llm.pricing import PRICES


class Probe(BaseModel):
    capital: str
    population_millions: float


def main(argv: list[str]) -> int:
    key = get_settings().openai_api_key
    if not key:
        print("OPENAI_API_KEY is not set. Add it to .env.", file=sys.stderr)
        return 1

    import openai

    ids = sorted(m.id for m in openai.OpenAI(api_key=key).models.list() if m.id.startswith(("gpt", "o")))
    print(f"{len(ids)} GPT/o-series models available to this key:")
    for model_id in ids:
        print(f"  {model_id}{'' if model_id in PRICES else '   (no price in pricing.py)'}")

    llm = LLM(api_key=key)
    for model in argv:
        try:
            r = llm.call_json(
                model=model, system="You answer geography questions.", schema=Probe, purpose="probe",
                messages=[{"role": "user", "content": "Capital and population of Singapore?"}],
            )
            cost = "unknown" if r.cost_usd is None else f"${r.cost_usd:.5f}"
            print(f"OK   {model}: {r.latency_ms} ms, {r.usage.tokens_in}+{r.usage.tokens_out} tokens, "
                  f"{cost}, valid first try: {r.valid_first_try}")
        except LLMError as e:
            print(f"FAIL {model}: {e} {e.errors}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
