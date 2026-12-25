"""Export one agent run as a publishable log: logs/a3/<name>.md (readable) and <name>.json (complete).

Phone numbers and email addresses are redacted from both. Model prompts and raw replies are left
out (they carry the whole private profile); each model call is listed by purpose, model, tokens,
cost and latency, so the run's cost can still be checked.

    python -m ascend.export_run 5                       # logs/a3/run-5-<company>.md / .json
    python -m ascend.export_run 5 --name goto_ds_payments
"""

import argparse
import json
import re
from pathlib import Path

from ascend.config import ROOT
from ascend.db.models import Job, LLMCall, Run, RunStep
from ascend.db.session import init_db, session
from ascend.redact import find_contacts, redact

OUT = ROOT / "logs" / "a3"
LIMIT = 1200  # characters of one step's content in the markdown; the JSON keeps everything


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:40] or "job"


def collect(run_id: int) -> dict:
    with session() as s:
        run = s.get(Run, run_id)
        if run is None:
            raise SystemExit(f"No run {run_id}.")
        job = s.get(Job, run.job_id) if run.job_id else None
        steps = s.query(RunStep).filter_by(run_id=run_id).order_by(RunStep.seq).all()
        calls = s.query(LLMCall).filter_by(run_id=run_id).order_by(LLMCall.id).all()
        return {
            "run": {"id": run.id, "kind": run.kind, "goal": run.goal, "status": run.status, "steps": run.steps,
                    "tokens_in": run.tokens_in, "tokens_out": run.tokens_out, "cost_usd": round(run.cost_usd, 4),
                    "started_at": run.started_at.isoformat(), "error": run.error,
                    "ended_at": run.ended_at.isoformat() if run.ended_at else None},
            "job": None if job is None else {
                "id": job.id, "company": job.company, "role": job.role, "url": job.url, "status": job.status,
                "consider_score": job.consider_score, "recommendation": job.recommendation,
                "summary": job.summary, "flags": job.flags, "jd_text": job.jd_text},
            "steps": [{"seq": x.seq, "type": x.type, "tool": x.tool, "content": x.content,
                       "latency_ms": x.latency_ms, "cost_usd": x.cost_usd} for x in steps],
            "llm_calls": [{"step": c.step_seq, "purpose": c.purpose, "model": c.model, "tokens_in": c.tokens_in,
                           "tokens_out": c.tokens_out, "tokens_cached": c.tokens_cached, "cost_usd": c.cost_usd,
                           "latency_ms": c.latency_ms, "attempt": c.attempt, "valid": c.valid,
                           "errors": c.errors} for c in calls],
        }


def _short(value) -> str:
    text = json.dumps(value, ensure_ascii=False, indent=1, default=str)
    return text if len(text) <= LIMIT else text[:LIMIT] + f"\n… ({len(text) - LIMIT} more characters in the JSON)"


def markdown(data: dict) -> str:
    run, job = data["run"], data["job"]
    title = " · ".join(x for x in [job["company"], job["role"]] if x) if job else run["kind"]
    lines = [f"# Run {run['id']}: {title or 'posting not read'}", ""]
    lines += [f"- Goal: {run['goal']}",
              f"- Status: **{run['status']}** · {run['steps']} steps · {len(data['llm_calls'])} model calls · "
              f"{run['tokens_in']:,} tokens in / {run['tokens_out']:,} out · **${run['cost_usd']:.3f}**",
              f"- Started {run['started_at']} · ended {run['ended_at']}"]
    if job:
        lines += [f"- Job: {job['url'] or 'pasted text'} · final status **{job['status']}** · "
                  f"consider {job['consider_score']} ({job['recommendation']})"]
        if job["summary"]:
            lines += ["", f"> {job['summary']}"]
        if job["flags"]:
            lines += ["", "Flags: " + ", ".join(job["flags"])]
    if job and job["jd_text"]:
        lines += ["", "<details><summary>The posting as the agent received it</summary>", "", "~~~~text",
                  job["jd_text"], "~~~~", "", "</details>"]
    lines += ["", "## Trace", ""]
    for st in data["steps"]:
        c = st["content"]
        meta = " · ".join(x for x in [f"{st['latency_ms']} ms" if st["latency_ms"] else "",
                                       f"${st['cost_usd']:.4f}" if st["cost_usd"] else ""] if x)
        head = f"**{st['seq']}. {st['type']}**" + (f" `{st['tool']}`" if st["tool"] else "") + (f" · {meta}" if meta else "")
        if st["type"] == "thought":
            lines += [f"{head}: {c.get('text', c)}", ""]
        elif st["type"] == "final":
            lines += [f"{head}: {c.get('answer', c)}", ""]
        else:
            lines += [head, "", "```json", _short(c), "```", ""]
    lines += ["## Model calls", "", "| step | purpose | model | in | out | cost | ms | valid |", "|---|---|---|---|---|---|---|---|"]
    for c in data["llm_calls"]:
        cost = f"${c['cost_usd']:.4f}" if c["cost_usd"] is not None else "?"
        lines.append(f"| {c['step']} | {c['purpose']} | {c['model']} | {c['tokens_in']} | {c['tokens_out']} | "
                     f"{cost} | {c['latency_ms']} | {'yes' if c['valid'] else 'no: ' + '; '.join(map(str, c['errors']))[:80]} |")
    return "\n".join(lines) + "\n"


def export(run_id: int, name: str | None = None, out: Path = OUT) -> tuple[Path, Path]:
    data = collect(run_id)
    if name is None:
        company = (data["job"] or {}).get("company") or data["run"]["kind"]
        name = f"run-{run_id}-{slug(company)}"
    out.mkdir(parents=True, exist_ok=True)
    md = redact(markdown(data))
    js = redact(json.dumps(data, ensure_ascii=False, indent=2, default=str))
    json.loads(js)  # redaction must leave valid JSON
    for text in (md, js):
        if hits := find_contacts(text):
            raise SystemExit(f"Refusing to write: contact details survived redaction: {hits[:3]}")
    paths = out / f"{name}.md", out / f"{name}.json"
    paths[0].write_text(md, encoding="utf-8")
    paths[1].write_text(js, encoding="utf-8")
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("run_id", type=int)
    parser.add_argument("--name", help="file name without extension")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    init_db()
    for p in export(args.run_id, args.name, args.out):
        print(p.relative_to(ROOT) if p.is_relative_to(ROOT) else p)


if __name__ == "__main__":
    main()
