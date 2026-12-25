from pathlib import Path

import pytest
from pydantic import ValidationError

from ascend.evidence import check_resume, numbers
from ascend.profile import Profile, load_profile
from ascend.resume import Resume

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def profile():
    return load_profile(ROOT / "data" / "profile.example.json")


@pytest.fixture
def resume():
    return Resume.model_validate_json((ROOT / "data" / "resume.example.json").read_text(encoding="utf-8"))


def first_bullet(resume):
    return resume.experience[0].roles[0].bullets[0]


def rules(issues):
    return sorted(i.rule for i in issues)


def test_example_resume_is_clean(resume, profile):
    assert check_resume(resume, profile) == []


def test_numbers():
    assert numbers("cut churn by 8% across 1,200 users in 3 weeks") == {("8", True), ("1200", False), ("3", False)}
    assert numbers("GPT-4.1 and Q3 and one-page 1 resume") == {("4.1", False)}


@pytest.mark.parametrize("planted, rule", [
    ("cut churn by 12% in the pilot", "number"),          # wrong number
    ("cut churn by 8 points", None),                       # same number, no % in claim: allowed
    ("scored 40000 customers weekly", "number"),           # invented scale
    ("Built the model in PySpark", "technology"),          # tool not used in this entry
    ("Built with sklearn and Airflow", "technology"),      # alias of scikit-learn, not in ACME_CHURN
    ("Built with Python and Airflow", None),               # both supported
    ("Deployed on AWS", "technology"),                     # in the skills list, but not in this entry
])
def test_planted_errors_in_a_bullet(resume, profile, planted, rule):
    first_bullet(resume).details = [planted]
    got = rules(check_resume(resume, profile))
    assert got == ([rule] if rule else [])


def test_unknown_evidence_id(resume, profile):
    first_bullet(resume).evidence_ids = ["ACME_FRAUD"]
    issues = check_resume(resume, profile)
    assert rules(issues) == ["evidence_id"] and "ACME_CHURN" in issues[0].fix_hint


def test_skill_not_in_profile(resume, profile):
    resume.skills[0].items.append("Kubernetes")
    assert rules(check_resume(resume, profile)) == ["skill"]


def test_familiar_skills_only_under_a_familiar_heading(resume, profile):
    from ascend.profile import FamiliarSkill
    from ascend.resume import SkillGroup
    profile.familiar = [FamiliarSkill(skill="PyTorch", source="course")]
    resume.skills[0].items.append("PyTorch")
    issues = check_resume(resume, profile)
    assert rules(issues) == ["skill"] and "only known from courses" in issues[0].message
    resume.skills[0].items.remove("PyTorch")
    resume.skills.append(SkillGroup(label="Familiar with", items=["PyTorch"]))
    assert check_resume(resume, profile) == []


def test_summary_is_checked_against_whole_profile(resume, profile):
    resume.summary = "Data Scientist with 3 years using Python, LangChain and Kubernetes; cut churn 8%."
    issues = check_resume(resume, profile)
    assert rules(issues) == ["technology"] and "Kubernetes" in issues[0].message


def test_profile_validation(profile):
    data = profile.model_dump()
    data["experiences"].append(dict(data["experiences"][0]))
    with pytest.raises(ValidationError, match="duplicate experience ids: ACME_CHURN"):
        Profile.model_validate(data)
    data = profile.model_dump()
    data["experiences"][0]["company"] = None
    with pytest.raises(ValidationError, match="work entries need company"):
        Profile.model_validate(data)
