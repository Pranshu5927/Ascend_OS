"""Tool: match each job requirement to evidence in the experience repository.

Code finds technology matches first; the model handles the rest (synonyms, broader skills).
Every match must quote its evidence word for word, and code checks the quote is really there.
"""

import re
from typing import Literal

from pydantic import BaseModel, Field

from ascend.agent.state import RunState
from ascend.evidence import Vocabulary
from ascend.profile import Profile
from ascend.tools.common import need, profile, update_analysis
from ascend.tools.registry import Tool


class Match(BaseModel):
    requirement: str
    kind: Literal["must", "nice"]
    status: Literal["strong", "partial", "gap"]
    experience_ids: list[str] = []
    evidence_quote: str | None = Field(None, description="Words copied exactly from one cited entry")
    note: str = Field(description="One short sentence: why this status")


class Matches(BaseModel):
    matches: list[Match]


SYSTEM = """You match job requirements to a candidate's recorded experience. Be strict and honest.
- strong: an entry clearly shows this skill or tool at the level asked.
- partial: related or lighter evidence (a similar tool, a smaller scale, a personal project for a work requirement).
- gap: nothing in the profile supports it. Never stretch evidence to avoid a gap.
For strong and partial, cite experience ids and copy a short evidence_quote word for word from one cited entry.
Degree and certification requirements are matched with the ids EDUCATION and CERTIFICATIONS.
Return exactly one item per requirement, in the order given, with the requirement text unchanged.
'Code-found technology matches' are verified facts you can rely on."""


def norm(text: str) -> str:
    text = text.lower().replace("\u2013", "-").replace("\u2014", "-").replace("\u2019", "'")
    return re.sub(r"\s+", " ", text).strip()


def code_hints(reqs: list[str], prof: Profile, vocab: Vocabulary) -> list[str]:
    hints = []
    for req in reqs:
        for tech in vocab.found_in(req):
            ids = [e.id for e in prof.experiences if vocab.supported(tech, e.evidence_text())]
            hints.append(f"'{req}': {tech} -> {', '.join(ids) if ids else 'no entry mentions it'}")
    return hints


def evidence_sources(prof: Profile) -> dict[str, str]:
    """Citable evidence: every experience entry, plus education and certifications."""
    sources = {e.id: e.evidence_text() for e in prof.experiences}
    sources["EDUCATION"] = "\n".join(f"{e.degree}, {e.institution}, {e.grade or ''}, {e.dates}" for e in prof.education)
    sources["CERTIFICATIONS"] = "\n".join(prof.certifications)
    return sources


def checker(reqs: list[tuple[str, str]], prof: Profile):
    sources = evidence_sources(prof)

    def check(result: Matches) -> list[str]:
        errors = []
        got = [norm(m.requirement) for m in result.matches]
        want = [norm(r) for r, _ in reqs]
        if got != want:
            missing = [r for r, _ in reqs if norm(r) not in got]
            errors.append(f"matches must list the {len(want)} requirements in order, text unchanged"
                          + (f"; missing: {missing[:5]}" if missing else ""))
        for i, m in enumerate(result.matches):
            if m.status == "gap":
                if m.experience_ids:
                    errors.append(f"matches.{i}: a gap cites no experience ids")
                continue
            if not m.experience_ids:
                errors.append(f"matches.{i} ({m.requirement}): {m.status} needs at least one experience id")
                continue
            unknown = [x for x in m.experience_ids if x not in sources]
            if unknown:
                errors.append(f"matches.{i}: unknown experience ids {unknown}")
                continue
            evidence = norm(" ".join(sources[x] for x in m.experience_ids))
            if not m.evidence_quote or norm(m.evidence_quote) not in evidence:
                errors.append(f"matches.{i} ({m.requirement}): evidence_quote must be copied exactly from "
                              f"{', '.join(m.experience_ids)}")
        return errors

    return check


def run(_args, state: RunState) -> dict:
    posting = state.artifacts["job"]
    prof = profile(state)
    vocab = Vocabulary(prof)
    reqs = [(r, "must") for r in posting.must_have] + [(r, "nice") for r in posting.nice_to_have]
    hints = code_hints([r for r, _ in reqs], prof, vocab)

    listing = "\n".join(f"{i + 1}. [{kind}] {r}" for i, (r, kind) in enumerate(reqs))
    message = (f"Role: {posting.role} at {posting.company}. Years asked: {posting.years_required or 'not stated'}. "
               f"Candidate has {prof.total_experience_years} years.\n\nRequirements:\n{listing}\n\n"
               "Code-found technology matches:\n" + ("\n".join(hints) or "(none)")
               + f"\n\nCandidate profile:\n{prof.for_prompt()}")
    result = state.llm.call_json(
        model=state.settings.writer_model, system=SYSTEM, schema=Matches, purpose="match_skills",
        messages=[{"role": "user", "content": message}], check=checker(reqs, prof),
    ).data

    must = [m for m in result.matches if m.kind == "must"]
    score = {"strong": 1.0, "partial": 0.5, "gap": 0.0}
    coverage = round(sum(score[m.status] for m in must) / len(must), 2) if must else None
    strengths = [m.model_dump() for m in result.matches if m.status != "gap"]
    gaps = [m.model_dump() for m in result.matches if m.status == "gap"]
    state.artifacts["match"] = {"matches": result.matches, "coverage": coverage}
    update_analysis(state, strengths=strengths, gaps=gaps, coverage=coverage)

    return {
        "must_have_coverage": coverage,
        "strong": [f"{m.requirement} <- {', '.join(m.experience_ids)}" for m in result.matches if m.status == "strong"],
        "partial": [f"{m.requirement} <- {', '.join(m.experience_ids)}: {m.note}" for m in result.matches
                    if m.status == "partial"],
        "gaps": [f"[{m.kind}] {m.requirement}" for m in result.matches if m.status == "gap"],
    }


TOOL = Tool(
    name="match_skills",
    description="Match every requirement of the job to evidence in the candidate's experience repository. "
                "Returns must-have coverage (0-1), strengths with experience ids, and gaps.",
    run=run,
    requires=lambda state, _args: need(state, "scrape_job"),
)
