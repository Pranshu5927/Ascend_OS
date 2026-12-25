"""Eval: profile fit on the 10 labelled job descriptions in data/eval/jd_fit.json.

For each JD the real tools run in order (scrape_job on the pasted text, match_skills, rate_profile)
against data/private/profile.json, in a throwaway database. The panel's median is compared with the
human-labelled fit range. Salary, goals and the resume are left out: they are not labelled, and
the fit rating is the number every later step is measured against.

    python -m ascend.eval                 # all 10, writes logs/a3/eval_jd_fit.md and .json
    python -m ascend.eval --only 01,10    # a subset (ids by prefix)
"""

import argparse
import json
import tempfile
import time
from pathlib import Path

from ascend.agent.state import RunState
from ascend.agent.trace import start_run
from ascend.config import ROOT, get_settings
from ascend.db.session import init_db
from ascend.jobs import create_job
from ascend.llm.client import LLM
from ascend.tools import match_skills, rate_profile, scrape_job
from ascend.tools.registry import Registry

TASKS = ROOT / "data" / "eval" / "jd_fit.json"
OUT = ROOT / "logs" / "a3"
STEPS = ["scrape_job", "match_skills", "rate_profile"]


def miss(median: float, lo: float, hi: float) -> float:
    """How far the median falls outside the labelled range (0 inside it)."""
    return round(max(lo - median, median - hi, 0.0), 2)


def ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    out = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return out


def spearman(a: list[float], b: list[float]) -> float | None:
    if len(a) < 3:
        return None
    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    var = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return round(cov / var, 3) if var else None


def run_task(task: dict, settings, registry: Registry) -> dict:
    job_id, _ = create_job(jd_text=task["jd"])
    run_id = start_run("eval", f"eval {task['id']}", job_id)
    state = RunState(run_id=run_id, settings=settings, llm=LLM(api_key=settings.openai_api_key), job_id=job_id)
    state.llm = state.llm.with_recorder(lambda call: state.add_cost(call["cost_usd"]))
    for name in STEPS:
        out = registry.execute(name, {}, state)
        if not out.ok:
            return {"id": task["id"], "error": f"{name}: {out.content.get('error')}", "cost_usd": round(state.cost_usd, 4)}
    panel = state.artifacts["profile_rating"]
    exp = task["expected"]
    return {
        "id": task["id"], "category": task["category"], "fit_min": exp["fit_min"], "fit_max": exp["fit_max"],
        "median": panel.median, "spread": panel.spread,
        "grades": {g["model"]: g["overall"] for g in panel.grades},
        "in_range": exp["fit_min"] <= panel.median <= exp["fit_max"],
        "miss": miss(panel.median, exp["fit_min"], exp["fit_max"]),
        "must_coverage": state.artifacts["match"]["coverage"],
        "cost_usd": round(state.cost_usd, 4), "seconds": round(state.elapsed(), 1),
    }


def report(rows: list[dict], models: list[str]) -> str:
    ok = [r for r in rows if "error" not in r]
    hits = sum(r["in_range"] for r in ok)
    rho = spearman([(r["fit_min"] + r["fit_max"]) / 2 for r in ok], [r["median"] for r in ok])
    lines = [
        "# Eval: profile fit on 10 labelled JDs", "",
        f"Graders: {', '.join(models)}. Profile: data/private/profile.json. Labels: data/eval/jd_fit.json.", "",
        f"- In labelled range: **{hits}/{len(ok)}**",
        f"- Mean distance outside the range: **{sum(r['miss'] for r in ok) / max(len(ok), 1):.2f}** points",
        f"- Rank correlation with label midpoints (Spearman): **{rho}**",
        f"- Errors: {len(rows) - len(ok)} · cost ${sum(r['cost_usd'] for r in rows):.3f} · "
        f"{sum(r.get('seconds', 0) for r in rows):.0f} s", "",
        "| JD | category | label | median | spread | must cov. | " + " | ".join(models) + " | in range |",
        "|---|---|---|---|---|---|" + "---|" * len(models) + "---|",
    ]
    for r in rows:
        if "error" in r:
            lines.append(f"| {r['id']} | | | error: {r['error']} |" + " |" * (len(models) + 3))
            continue
        g = " | ".join(f"{r['grades'].get(m, '—')}" for m in models)
        mark = "yes" if r["in_range"] else f"no ({r['miss']:+.1f})" if r["median"] > r["fit_max"] else f"no (−{r['miss']:.1f})"
        lines.append(f"| {r['id']} | {r['category']} | {r['fit_min']}–{r['fit_max']} | {r['median']} | "
                     f"{r['spread']} | {r['must_coverage']} | {g} | {mark} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--only", help="comma-separated id prefixes, e.g. 01,04,10")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()

    tasks = json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]
    if args.only:
        wanted = [p.strip() for p in args.only.split(",")]
        tasks = [t for t in tasks if any(t["id"].startswith(p) for p in wanted)]

    settings = get_settings()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        settings = settings.model_copy(update={"storage_dir": Path(tmp)})
        init_db(f"sqlite:///{(Path(tmp) / 'eval.db').as_posix()}")
        registry = Registry([scrape_job.TOOL, match_skills.TOOL, rate_profile.TOOL])
        rows = []
        for t in tasks:
            started = time.monotonic()
            row = run_task(t, settings, registry)
            rows.append(row)
            print(f"{t['id']:<34} {row.get('median', 'ERR')!s:>5}  label {t['expected']['fit_min']}-"
                  f"{t['expected']['fit_max']}  ${row['cost_usd']:.3f}  {time.monotonic() - started:.0f}s"
                  + (f"  {row['error']}" if "error" in row else ""))

    args.out.mkdir(parents=True, exist_ok=True)
    md = report(rows, settings.grader_models)
    (args.out / "eval_jd_fit.md").write_text(md, encoding="utf-8")
    (args.out / "eval_jd_fit.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print("\n" + md)


if __name__ == "__main__":
    main()
