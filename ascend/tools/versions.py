"""Resume versions: numbering, storage, the feedback a rewrite receives, and choosing the best one.

In a run, state.versions[n] holds everything known about version n:
    draft, resume        what tailor_resume wrote and the Resume code assembled from it
    feedback_from        the version it rewrote, if any
    validation           validate_resume's result: {"passed", "issues"}
    render_error         why LaTeX failed, if it did
    pdf                  render_pdf's result: {"path", "pages", "log"}
    check                check_pdf's result: {"passed", "pages", "issues", "text", ...}
    grades               grade_resume's PanelResult
"""

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func

from ascend.agent.state import RunState
from ascend.db.models import ResumeVersion
from ascend.db.session import session


def get(state: RunState, n: int) -> dict[str, Any] | None:
    return state.versions.get(n)


def exists(state: RunState, n: int) -> str | None:
    """Precondition: version n was written in this run."""
    if n in state.versions:
        return None
    if not state.versions:
        return "no resume version exists yet. Call tailor_resume first."
    known = ", ".join(str(v) for v in sorted(state.versions))
    return f"version {n} does not exist. Versions so far: {known}."


def next_number(state: RunState) -> int:
    """Numbers continue across runs of the same job, so a rerun never overwrites old versions."""
    with session() as s:
        stored = s.query(func.max(ResumeVersion.version)).filter_by(job_id=state.job_id).scalar() or 0
    return max([stored, *state.versions]) + 1


def save(state: RunState, n: int, **fields) -> None:
    """Create or update version n's row."""
    with session() as s:
        row = s.query(ResumeVersion).filter_by(job_id=state.job_id, version=n).one_or_none()
        if row is None:
            row = ResumeVersion(job_id=state.job_id, version=n, run_id=state.run_id)
            s.add(row)
        for k, v in fields.items():
            setattr(row, k, v)
        s.commit()


def blocking(issues: list[dict]) -> list[dict]:
    return [i for i in issues if i["severity"] == "error"]


def issue_line(issue: dict) -> str:
    return f"{issue['path']} [{issue['rule']}] {issue['message']} -> {issue['fix_hint']}"


def feedback(v: dict[str, Any], profile_median: float | None) -> list[str]:
    """Everything a rewrite of this version must address, most important first."""
    lines: list[str] = []
    if validation := v.get("validation"):
        errors = blocking(validation["issues"])
        warnings = [i for i in validation["issues"] if i["severity"] != "error"]
        lines += [f"MUST FIX: {issue_line(i)}" for i in errors]
        lines += [f"SHOULD FIX: {issue_line(i)}" for i in warnings]
    if err := v.get("render_error"):
        lines.append(f"MUST FIX: LaTeX could not compile this version: {err}")
    if check := v.get("check"):
        lines += [f"MUST FIX: {msg}" for msg in check["issues"]]
        if check.get("space_left_pct") is not None and check["passed"] and check["space_left_pct"] >= 12:
            lines.append(f"NOTE: about {check['space_left_pct']}% of the page is empty; there is room for "
                         "one more relevant bullet or project.")
    if panel := v.get("grades"):
        ceiling = f" (the full profile scored {profile_median})" if profile_median is not None else ""
        lines.append(f"GRADERS: median {panel.median}{ceiling}. Their suggested fixes, which must still "
                     "respect the evidence:")
        lines += [f"  - {fix}" for fix in panel.fixes()]
    return lines


@dataclass
class Choice:
    version: int | None
    accepted: bool  # graded, and close enough to the profile's own rating
    flags: list[str] = field(default_factory=list)
    reason: str = ""


def best_version(versions: dict[int, dict[str, Any]], profile_median: float | None, margin: float) -> Choice:
    """The best resume: passed validation and the PDF check, highest median grade (the later version
    wins a tie). Accepted when its median >= profile rating - margin; otherwise flagged."""

    def passed(v, key):
        return bool(v.get(key)) and v[key]["passed"]

    graded = {n: v for n, v in versions.items()
              if passed(v, "validation") and passed(v, "check") and v.get("grades")}
    if graded:
        n = max(graded, key=lambda k: (graded[k]["grades"].median, k))
        median = graded[n]["grades"].median
        if profile_median is None or median >= profile_median - margin:
            return Choice(n, True, [], f"v{n}: median {median}, profile rating {profile_median}")
        return Choice(n, False, ["below_profile_ceiling"],
                      f"v{n}: median {median} is below profile rating {profile_median} - {margin}")

    checked = [n for n, v in versions.items() if passed(v, "validation") and passed(v, "check")]
    if checked:
        n = max(checked)
        return Choice(n, False, ["not_graded"], f"v{n} passed every check but was not graded")
    valid = [n for n, v in versions.items() if passed(v, "validation")]
    if valid:
        n = max(valid)
        return Choice(n, False, ["pdf_check_not_passed"], f"v{n} passed validation but not the PDF check")
    return Choice(None, False, ["no_valid_resume"], "no version passed validation")
