"""Command line: add a job and watch the agent work, or look at saved jobs.

    python -m ascend.cli add --url https://careers.example.com/jobs/123
    python -m ascend.cli add --text jd.txt
    python -m ascend.cli jobs
    python -m ascend.cli show 3
"""

import argparse
import json
import sys
from pathlib import Path

from ascend.db.models import Job, Run
from ascend.db.session import session


def _short(value, limit=300) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + "..."


def print_step(record: dict) -> None:
    kind, tool, content = record["type"], record.get("tool"), record["content"]
    if kind == "thought":
        print(f"\n[{record['seq']}] thought: {content['text']}")
    elif kind == "tool_call":
        print(f"[{record['seq']}] call {tool} {_short(content.get('args', {}))}")
    elif kind == "tool_result":
        status = "ok" if content.get("ok") else content.get("kind", "error")
        body = {k: v for k, v in content.items() if k not in ("ok", "kind", "trace")}
        print(f"[{record['seq']}] result {tool} ({status}): {_short(body, 600)}")
    elif kind == "final":
        print(f"\n[{record['seq']}] FINAL: {content['answer']}")
    else:
        print(f"[{record['seq']}] {kind}: {_short(content)}")
    sys.stdout.flush()


def cmd_add(args) -> int:
    from ascend.agent.job_agent import run_job
    from ascend.jobs import JobInputError, create_job

    text = Path(args.text).read_text(encoding="utf-8") if args.text else None
    try:
        job_id, created = create_job(url=args.url, jd_text=text)
    except JobInputError as e:
        print(e, file=sys.stderr)
        return 2
    if not created and not args.rerun:
        print(f"Already added as job {job_id}. Use --rerun to run the agent again.")
        return 0
    run_id, result = run_job(job_id, listener=print_step)
    with session() as s:
        run, job = s.get(Run, run_id), s.get(Job, job_id)
        print(f"\nRun {run_id}: {result.status}, {run.steps} steps, ${run.cost_usd:.3f}"
              f"{' (some costs unknown)' if run.cost_unknown else ''}")
        print(f"Job {job_id}: {job.company} | {job.role} | {job.status} | {job.recommendation} "
              f"({job.consider_score})")
    return 0 if result.status == "done" else 1


def cmd_jobs(_args) -> int:
    with session() as s:
        for j in s.query(Job).order_by(Job.consider_score.desc().nulls_last()):
            print(f"{j.id:>3}  {j.status:<12} {str(j.consider_score or '-'):>5}  {j.recommendation or '-':<15} "
                  f"{j.company or '?'} | {j.role or '?'}")
    return 0


def cmd_show(args) -> int:
    with session() as s:
        j = s.get(Job, args.job_id)
        if j is None:
            print(f"No job {args.job_id}.", file=sys.stderr)
            return 1
        print(f"{j.company} | {j.role} | {j.city}, {j.country}\nStatus: {j.status}  Score: {j.consider_score} "
              f"({j.recommendation})\nFlags: {', '.join(j.flags) or '-'}\n\n{j.summary or ''}\n")
        for r in j.resumes:
            print(f"  v{r.version}: passed={r.passed} pages={r.page_count} median={r.median}"
                  f"{'  BEST' if r.is_best else ''}  {r.pdf_path or ''}")
        for e in j.events:
            print(f"  {e.created_at:%Y-%m-%d %H:%M} [{e.kind}] {e.text}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="ascend")
    sub = parser.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add", help="Add a job and run the agent")
    src = add.add_mutually_exclusive_group(required=True)
    src.add_argument("--url")
    src.add_argument("--text", help="File with the pasted JD text")
    add.add_argument("--rerun", action="store_true", help="Run again for a URL that was already added")
    add.set_defaults(fn=cmd_add)
    sub.add_parser("jobs", help="List jobs").set_defaults(fn=cmd_jobs)
    show = sub.add_parser("show", help="Show one job")
    show.add_argument("job_id", type=int)
    show.set_defaults(fn=cmd_show)
    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
