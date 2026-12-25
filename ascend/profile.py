"""The career profile (experience repository) and career goals: load and validate."""

import json
import re
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ascend.config import get_settings
from ascend.resume import Resume


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Experience(Strict):
    id: str = Field(pattern=r"^[A-Z][A-Z0-9_]+$")
    type: Literal["work", "internship", "personal_project", "recognition", "education", "volunteer"]
    company: str | None = None
    role: str | None = None
    dates: str | None = None
    status: str | None = None
    link: str | None = None
    problem: str | None = None
    what_i_did: str
    tech: list[str] = []
    impact: str | None = None
    skills_demonstrated: list[str] = []
    # Where a fact comes from when public material does not show it, e.g. "confirmed by the user".
    evidence_note: str | None = None

    @model_validator(mode="after")
    def _work_needs_company(self):
        if self.type in ("work", "internship") and not (self.company and self.role and self.dates):
            raise ValueError(f"{self.id}: work entries need company, role and dates")
        return self

    def evidence_text(self) -> str:
        """Everything a claim citing this entry may draw on."""
        parts = [self.company, self.role, self.dates, self.problem, self.what_i_did, self.impact,
                 ", ".join(self.tech), ", ".join(self.skills_demonstrated)]
        return "\n".join(p for p in parts if p)


class EducationEntry(Strict):
    institution: str
    degree: str
    grade: str | None = None
    dates: str


class FamiliarSkill(Strict):
    """Known from courses or study, not used in work or projects: never claimed as experience."""

    skill: str
    source: str


class Profile(Strict):
    name: str
    source: str | None = None
    location: str
    headline: str
    total_experience_years: float
    skills: dict[str, list[str]]
    certifications: list[str] = []
    familiar: list[FamiliarSkill] = []
    education: list[EducationEntry] = []
    experiences: list[Experience] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_ids(self):
        dupes = [i for i, n in Counter(e.id for e in self.experiences).items() if n > 1]
        if dupes:
            raise ValueError(f"duplicate experience ids: {', '.join(dupes)}")
        return self

    def by_id(self, exp_id: str) -> Experience | None:
        return next((e for e in self.experiences if e.id == exp_id), None)

    def all_skills(self) -> list[str]:
        """Skills used in work or projects. Familiar (course-only) skills are not included."""
        return [s for group in self.skills.values() for s in group] + self.certifications

    def familiar_skills(self) -> list[str]:
        return [f.skill for f in self.familiar]

    def full_text(self) -> str:
        """The whole profile as evidence, for text that cites no single entry (the summary)."""
        head = [self.headline, f"{self.total_experience_years} years of experience", ", ".join(self.all_skills())]
        head += [f"{e.degree}, {e.institution}, {e.grade or ''}, {e.dates}" for e in self.education]
        return "\n".join(head + [e.evidence_text() for e in self.experiences])

    def for_prompt(self) -> str:
        return json.dumps(self.model_dump(exclude_none=True), ensure_ascii=False, indent=1)


class SalaryExpectation(Strict):
    """Annual figures in one market's currency."""

    market: str  # e.g. "Singapore", "India"
    currency: str  # ISO code, e.g. SGD, INR
    basis: str = "base"  # base salary, or "ctc" (India quotes total cost to company)
    floor_annual: float
    target_min_annual: float
    target_max_annual: float | None = None  # None means "or more"
    total_comp_min_annual: float | None = None
    total_comp_max_annual: float | None = None  # None means "or more"


class Goals(Strict):
    """What the user wants from their career, so roles can be judged against it."""

    objective: str
    target_roles: list[str] = Field(min_length=1, description="In order of preference")
    role_notes: list[str] = []  # how to trade off title, role quality and company
    primary_locations: list[str] = Field(min_length=1)
    secondary_locations: list[str] = []
    excluded_locations: list[str] = []
    remote: str | None = None
    priority_companies: list[str] = []
    target_company_categories: list[str] = []
    company_types: list[str] = Field(default_factory=list, description="In order of preference")
    company_notes: list[str] = []
    target_industries: list[str] = []
    salary: list[SalaryExpectation] = []
    salary_notes: list[str] = []
    vision_3y: list[str] = []
    vision_5y: list[str] = []
    must_haves: list[str] = []
    deal_breakers: list[str] = []
    timing: list[str] = []
    notes: str | None = None

    def salary_for(self, currency: str) -> SalaryExpectation | None:
        return next((s for s in self.salary if s.currency.upper() == currency.upper()), None)

    def for_prompt(self) -> str:
        return json.dumps(self.model_dump(exclude_none=True), ensure_ascii=False, indent=1)


def _private(name: str) -> Path:
    return get_settings().private_dir / name


def load_profile(path: Path | None = None) -> Profile:
    return Profile.model_validate_json((path or _private("profile.json")).read_text(encoding="utf-8"))


def load_goals(path: Path | None = None) -> Goals:
    return Goals.model_validate_json((path or _private("goals.json")).read_text(encoding="utf-8"))


def load_base_resume(path: Path | None = None) -> Resume:
    """The user's own resume: contact details, education and locations are copied from it."""
    return Resume.model_validate_json((path or _private("resume.json")).read_text(encoding="utf-8"))


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
