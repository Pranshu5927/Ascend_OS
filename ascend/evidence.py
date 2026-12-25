"""Code checks that a resume claims nothing its evidence does not support.

Deterministic, so it cannot be talked around: every number and every known technology in a
claim must appear in the experience entries the claim cites.

    python -m ascend.evidence data/private/resume.json     # check a resume against the profile
"""

import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from ascend.profile import Profile, load_profile
from ascend.resume import Resume

# Technologies we recognise in claims, beyond those listed in the profile. Grouped by canonical
# name; a claim using any spelling is satisfied by evidence using any spelling of the same group.
COMMON_TECH: dict[str, list[str]] = {
    "Python": ["python"], "SQL": ["sql"], "Scala": ["scala"], "Java": ["java"],
    "JavaScript": ["javascript", "js"], "TypeScript": ["typescript"], "Bash": ["bash", "shell scripting"],
    "Spark": ["spark", "spark sql"], "PySpark": ["pyspark"], "Hadoop": ["hadoop"], "Hive": ["hive"],
    "Databricks": ["databricks"], "Snowflake": ["snowflake"], "BigQuery": ["bigquery"], "Redshift": ["redshift"],
    "Airflow": ["airflow"], "dbt": ["dbt"], "Kafka": ["kafka"], "Flink": ["flink"],
    "AWS": ["aws", "amazon web services"], "EMR": ["emr", "aws emr"], "S3": ["s3"], "SageMaker": ["sagemaker"],
    "GCP": ["gcp", "google cloud"], "Azure": ["azure"],
    "Docker": ["docker"], "Kubernetes": ["kubernetes", "k8s"], "Terraform": ["terraform"],
    "GitHub Actions": ["github actions"], "Jenkins": ["jenkins"], "Git": ["git"],
    "pandas": ["pandas"], "NumPy": ["numpy"], "scikit-learn": ["scikit-learn", "sklearn", "scikit learn"],
    "XGBoost": ["xgboost"], "LightGBM": ["lightgbm"], "CatBoost": ["catboost"],
    "TensorFlow": ["tensorflow"], "PyTorch": ["pytorch"], "Keras": ["keras"],
    "Hugging Face": ["hugging face", "huggingface", "transformers library"],
    "sentence-transformers": ["sentence-transformers"],
    "LangChain": ["langchain"], "LangGraph": ["langgraph"], "LlamaIndex": ["llamaindex"],
    "OpenAI": ["openai", "openai sdk", "gpt-4.1", "gpt-4.1-mini", "gpt-4o", "gpt"],
    "MLflow": ["mlflow"], "Kubeflow": ["kubeflow"],
    "FastAPI": ["fastapi"], "Flask": ["flask"], "Django": ["django"], "Streamlit": ["streamlit"],
    "React": ["react"], "Node.js": ["node.js", "nodejs"], "Next.js": ["next.js", "nextjs"],
    "PostgreSQL": ["postgresql", "postgres"], "MySQL": ["mysql"], "MongoDB": ["mongodb"], "Redis": ["redis"],
    "Elasticsearch": ["elasticsearch"], "FAISS": ["faiss"], "Pinecone": ["pinecone"],
    "Tableau": ["tableau"], "Power BI": ["power bi", "powerbi"], "Looker": ["looker"], "Excel": ["excel"],
    "OpenCV": ["opencv"], "Statsmodels": ["statsmodels"],
}

# Evidence for a narrower tool also supports the broader claim: PySpark work is Spark work.
IMPLIED_BY: dict[str, list[str]] = {
    "Spark": ["pyspark"],
    "AWS": ["emr", "aws emr", "s3", "sagemaker"],
}

_NUMBER = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)*)(\s?%)?")
_IGNORED_NUMBERS = {"1"}  # "one-page", "1:1" and similar add no claim of their own


@dataclass
class Issue:
    path: str
    rule: str
    message: str
    fix_hint: str


def _pattern(term: str) -> re.Pattern:
    return re.compile(r"(?<![\w.+-])" + re.escape(term.lower()) + r"(?![\w+]|-\w)")


def _mentions(text: str, spellings: list[str]) -> bool:
    low = text.lower()
    return any(_pattern(s).search(low) for s in spellings)


def numbers(text: str) -> set[tuple[str, bool]]:
    """Numbers in a text, as (value, is_percent). '1,200' -> '1200'."""
    out = set()
    for value, pct in _NUMBER.findall(text):
        value = value.replace(",", "")
        if "." in value and float(value).is_integer():
            value = str(int(float(value)))  # "3.0" -> "3"
        if value not in _IGNORED_NUMBERS:
            out.add((value, bool(pct)))
    return out


class Vocabulary:
    def __init__(self, profile: Profile):
        self.groups: dict[str, list[str]] = {k: list(v) for k, v in COMMON_TECH.items()}
        for exp in profile.experiences:
            for tech in exp.tech:
                if not any(tech.lower() in v for v in self.groups.values()):
                    self.groups.setdefault(tech, [tech.lower()])

    def found_in(self, text: str) -> list[str]:
        return [name for name, spellings in self.groups.items() if _mentions(text, spellings)]

    def supported(self, name: str, evidence: str) -> bool:
        return _mentions(evidence, self.groups[name] + IMPLIED_BY.get(name, []))


def check_claim(text: str, evidence: str, vocab: Vocabulary, path: str, cited: str) -> list[Issue]:
    issues = []
    have = numbers(evidence)
    have_values = {v for v, _ in have}
    for value, pct in sorted(numbers(text)):
        if (value, pct) in have or (not pct and value in have_values):
            continue
        shown = value + ("%" if pct else "")
        issues.append(Issue(path, "number", f"'{shown}' does not appear in {cited}.",
                            f"Use only numbers stated in {cited}, or cite the entry that states {shown}."))
    for tech in vocab.found_in(text):
        if not vocab.supported(tech, evidence):
            issues.append(Issue(path, "technology", f"'{tech}' is not mentioned in {cited}.",
                                f"Remove '{tech}', or cite an entry that used it."))
    return issues


def _evidence(profile: Profile, ids: list[str], path: str) -> tuple[str, list[Issue]]:
    issues, texts = [], []
    for exp_id in ids:
        exp = profile.by_id(exp_id)
        if exp is None:
            known = ", ".join(e.id for e in profile.experiences)
            issues.append(Issue(path, "evidence_id", f"Unknown experience id '{exp_id}'.", f"Use one of: {known}."))
        else:
            texts.append(exp.evidence_text())
    return "\n".join(texts), issues


def check_resume(resume: Resume, profile: Profile) -> list[Issue]:
    vocab = Vocabulary(profile)
    issues: list[Issue] = []

    issues += check_claim(resume.summary, profile.full_text(), vocab, "summary", "the profile")

    for i, emp in enumerate(resume.experience):
        for j, role in enumerate(emp.roles):
            for k, bullet in enumerate(role.bullets):
                path = f"experience[{i}].roles[{j}].bullets[{k}]"
                evidence, bad_ids = _evidence(profile, bullet.evidence_ids, path)
                issues += bad_ids
                if bad_ids:
                    continue
                cited = " + ".join(bullet.evidence_ids)
                for n, line in enumerate(bullet.headline):
                    issues += check_claim(line, evidence, vocab, f"{path}.headline[{n}]", cited)
                for n, line in enumerate(bullet.details):
                    issues += check_claim(line, evidence, vocab, f"{path}.details[{n}]", cited)
                seen = set()
                for n, line in enumerate(bullet.details):
                    if line.strip().lower() in seen:
                        issues.append(Issue(f"{path}.details[{n}]", "duplicate", "Repeated detail.", "Remove it."))
                    seen.add(line.strip().lower())

    for kind, items in (("projects", resume.projects), ("awards", resume.awards)):
        for i, item in enumerate(items):
            path = f"{kind}[{i}]"
            evidence, bad_ids = _evidence(profile, item.evidence_ids, path)
            issues += bad_ids
            if not bad_ids:
                title = getattr(item, "name", None) or getattr(item, "title")
                issues += check_claim(f"{title}. {item.text}", evidence, vocab, path, " + ".join(item.evidence_ids))

    known = {s.lower() for s in profile.all_skills()} | {t.lower() for e in profile.experiences for t in e.tech}
    familiar = {s.lower() for s in profile.familiar_skills()}
    for i, group in enumerate(resume.skills):
        familiar_group = "familiar" in group.label.lower()
        for item in group.items:
            if item.lower() in known:
                continue
            if item.lower() in familiar:
                if not familiar_group:
                    issues.append(Issue(f"skills[{i}]", "skill",
                                        f"'{item}' is only known from courses, not used in work or projects.",
                                        "Move it to a group labelled 'Familiar with', or remove it."))
                continue
            issues.append(Issue(f"skills[{i}]", "skill", f"Skill '{item}' is not in the profile.",
                                "List only skills from the profile's skills or an entry's tech."))
    return issues


def main(argv: list[str]) -> int:
    resume = Resume.model_validate_json(Path(argv[0]).read_text(encoding="utf-8"))
    issues = check_resume(resume, load_profile())
    for issue in issues:
        print(f"{issue.path} [{issue.rule}] {issue.message}  ->  {issue.fix_hint}")
    print(f"{len(issues)} issue(s)")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))


__all__ = ["Issue", "Vocabulary", "check_claim", "check_resume", "numbers", "asdict"]
