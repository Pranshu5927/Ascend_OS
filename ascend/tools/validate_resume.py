"""Tool: check a resume version against the evidence before it is rendered.

Layer 1, code (always blocking): ids exist, every number and technology appears in the cited entries,
skills exist in the profile, no empty, duplicate or overlong lines.
Layer 2, a model: is each claim supported, overstated or unsupported by its cited entries, and is the
language correct. Unsupported claims block; overstated claims and language problems are warnings.
"""

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ascend.agent.state import RunState
from ascend.evidence import check_resume
from ascend.profile import Profile
from ascend.resume import Resume
from ascend.tools import versions
from ascend.tools.common import profile
from ascend.tools.registry import Tool

MAX_HEADLINE = 90  # longer bold headlines wrap onto a second line
MAX_DETAIL = 230
MAX_SUMMARY = 420
MAX_PROJECT = 260


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(description="Resume version number, from tailor_resume")


def claims(resume: Resume) -> list[tuple[str, str, list[str] | None]]:
    """Every checkable line: (path, text, cited ids). None means the whole profile (the summary)."""
    out: list[tuple[str, str, list[str] | None]] = [("summary", resume.summary, None)]
    for i, emp in enumerate(resume.experience):
        for j, role in enumerate(emp.roles):
            for k, b in enumerate(role.bullets):
                path = f"experience[{i}].roles[{j}].bullets[{k}]"
                out.append((f"{path}.headline", " | ".join(b.headline), b.evidence_ids))
                out += [(f"{path}.details[{n}]", d, b.evidence_ids) for n, d in enumerate(b.details)]
    out += [(f"projects[{i}]", f"{p.name}: {p.text}", p.evidence_ids) for i, p in enumerate(resume.projects)]
    out += [(f"awards[{i}]", f"{a.title}: {a.text}", a.evidence_ids) for i, a in enumerate(resume.awards)]
    return out


def _issue(path, layer, rule, severity, message, fix_hint) -> dict:
    return {"path": path, "layer": layer, "rule": rule, "severity": severity, "message": message, "fix_hint": fix_hint}


def code_issues(resume: Resume, prof: Profile) -> list[dict]:
    issues = [_issue(i.path, "code", i.rule, "error", i.message, i.fix_hint) for i in check_resume(resume, prof)]
    seen: dict[str, str] = {}
    limits = {"summary": MAX_SUMMARY, "headline": MAX_HEADLINE, "details": MAX_DETAIL,
              "projects": MAX_PROJECT, "awards": MAX_PROJECT}
    for path, text, _ in claims(resume):
        if not text.strip(" |:"):
            issues.append(_issue(path, "code", "empty", "error", "Empty line.", "Write it or remove it."))
            continue
        kind = next(k for k in ("headline", "details", "projects", "awards", "summary") if k in path)
        if len(text) > limits[kind]:
            issues.append(_issue(path, "code", "length", "error",
                                 f"{len(text)} characters; the limit is {limits[kind]}.",
                                 "Shorten it: keep the result and the method, drop filler words."))
        key = " ".join(text.lower().split())
        if key in seen:
            issues.append(_issue(path, "code", "duplicate", "error", f"Repeats {seen[key]}.", "Remove one of them."))
        seen.setdefault(key, path)
    return issues


class ClaimProblem(BaseModel):
    path: str = Field(description="Copied exactly from the list")
    verdict: Literal["overstated", "unsupported"]
    reason: str = Field(description="One sentence naming the words that go beyond the evidence")
    fix: str = Field(description="A rewrite of the line, or the change to make, that the evidence supports")


class LanguageProblem(BaseModel):
    path: str
    problem: str = Field(description="Grammar, spelling, tense or unclear wording")
    fix: str


class Review(BaseModel):
    claims: list[ClaimProblem] = Field(default_factory=list, description="Only lines that are not supported")
    language: list[LanguageProblem] = []


SYSTEM = """You check a tailored resume against the candidate's recorded evidence, line by line.
For each line, compare it with the entries it cites (the summary may draw on the whole profile).
- supported: everything it says is in the cited entries, though worded differently. Do not list it.
- overstated: the evidence supports a weaker version: a bigger role ("led" when the entry says
  "supported" or "contributed"), a wider scope, production for a pilot, certainty for an estimate.
- unsupported: it states a fact, result, tool or responsibility the cited entries do not contain.
Fair summarising is not overstating. Judge meaning, not exact words.
Also list real language problems: grammar, spelling, mixed tense within a role, unclear wording.
Use paths exactly as given. Report nothing when there is nothing wrong."""


def review(state: RunState, resume: Resume, prof: Profile) -> tuple[list[dict], Review]:
    items = claims(resume)
    paths = {p for p, _, _ in items}
    lines = [f"{p} [cites: {', '.join(ids) if ids else 'whole profile'}]\n  {text}" for p, text, ids in items]
    evidence = "\n\n".join(f"[{e.id}]\n{e.evidence_text()}" for e in prof.experiences)
    overview = f"{prof.headline}; {prof.total_experience_years} years; skills: {', '.join(prof.all_skills())}"
    message = f"PROFILE OVERVIEW\n{overview}\n\nEVIDENCE ENTRIES\n{evidence}\n\nRESUME LINES\n" + "\n".join(lines)

    def check(r: Review) -> list[str]:
        bad = [x.path for x in [*r.claims, *r.language] if x.path not in paths]
        return [f"unknown paths {bad[:5]}: copy paths exactly from RESUME LINES"] if bad else []

    result = state.llm.call_json(model=state.settings.writer_model, system=SYSTEM, schema=Review,
                                 purpose="validate_resume:claims", check=check,
                                 messages=[{"role": "user", "content": message}]).data
    issues = [_issue(c.path, "llm", c.verdict, "error" if c.verdict == "unsupported" else "warning",
                     c.reason, c.fix) for c in result.claims]
    issues += [_issue(x.path, "llm", "language", "warning", x.problem, x.fix) for x in result.language]
    return issues, result


def run(args: Args, state: RunState) -> dict:
    v = state.versions[args.version]
    prof = profile(state)
    issues = code_issues(v["resume"], prof)
    llm_issues, _ = review(state, v["resume"], prof)
    issues += llm_issues
    errors = versions.blocking(issues)
    passed = not errors
    v["validation"] = {"passed": passed, "issues": issues}
    versions.save(state, args.version, validation=json.loads(json.dumps(v["validation"])), passed=passed)

    shown = errors + [i for i in issues if i["severity"] != "error"]
    return {
        "version": args.version,
        "passed": passed,
        "errors": len(errors),
        "warnings": len(issues) - len(errors),
        "issues": [f"[{i['severity']}] {versions.issue_line(i)}" for i in shown[:15]],
        "next": f"Call render_pdf with version={args.version}." if passed else
                f"Call tailor_resume with feedback_from={args.version} to fix the errors.",
    }


TOOL = Tool(
    name="validate_resume",
    description="Check a resume version against the evidence: code checks numbers, technologies, ids, skills "
                "and length; a model flags unsupported or overstated claims and language problems. A version "
                "must pass before it can be rendered.",
    run=run, args=Args,
    requires=lambda state, args: versions.exists(state, args.version),
)
