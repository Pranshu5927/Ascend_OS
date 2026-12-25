"""The structured resume that the LaTeX template is filled from. All text is plain text, never LaTeX."""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def _check_url(url: str) -> str:
    if not url.startswith(("https://", "http://", "mailto:")):
        raise ValueError("must start with https://, http:// or mailto:")
    if any(c.isspace() or c in '\\{}<>"^`|' or not c.isprintable() for c in url):
        raise ValueError("contains characters that must be percent-encoded")
    return url


Url = Annotated[str, AfterValidator(_check_url)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Link(Model):
    label: str
    url: Url


class Contact(Model):
    location: str
    phone: str | None = None
    email: str
    links: list[Link] = []


class Bullet(Model):
    """A headline (one part, or problem / method / impact) with supporting details."""

    evidence_ids: list[str] = Field(min_length=1)
    headline: list[str] = Field(min_length=1, max_length=3)
    details: list[str] = Field(min_length=1)


class Role(Model):
    title: str
    dates: str
    bullets: list[Bullet] = Field(min_length=1)


class Employer(Model):
    company: str
    location: str
    roles: list[Role] = Field(min_length=1)


class Project(Model):
    evidence_ids: list[str] = Field(min_length=1)
    name: str
    url: Url | None = None
    text: str


class Award(Model):
    evidence_ids: list[str] = Field(min_length=1)
    title: str
    text: str


class SkillGroup(Model):
    label: str
    items: list[str] = Field(min_length=1)


class Education(Model):
    institution: str
    location: str
    degree: str
    dates: str


class Resume(Model):
    name: str
    contact: Contact
    summary: str
    experience: list[Employer] = []
    projects: list[Project] = []
    awards: list[Award] = []
    skills: list[SkillGroup] = []
    education: list[Education] = []
