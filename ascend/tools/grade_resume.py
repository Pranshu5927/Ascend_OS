"""Tool: grade a finished resume with the same panel and rubric that rated the full profile.

The graders read the text extracted from the PDF: what a recruiter or an applicant tracking system sees.
"""

from pydantic import BaseModel, ConfigDict, Field

from ascend.agent.state import RunState
from ascend.grading import grade
from ascend.tools import versions
from ascend.tools.common import job_brief
from ascend.tools.registry import Tool

SUSPICIOUSLY_HIGH = 1.5  # a resume scoring this far above the full profile may be keyword-stuffed


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(description="A resume version that passed check_pdf")


def run(args: Args, state: RunState) -> dict:
    v = state.versions[args.version]
    panel = grade(state.llm, state.settings.grader_models, "resume", v["check"]["text"], job_brief(state),
                  purpose="grade_resume")
    v["grades"] = panel
    versions.save(state, args.version, grades=panel.grades + panel.failed, median=panel.median)

    rating = state.artifacts.get("profile_rating")
    ceiling = rating.median if rating else None
    margin = state.settings.ceiling_margin
    meets = ceiling is None or panel.median >= ceiling - margin
    left = state.settings.max_resume_versions - len(state.versions)
    flags = []
    if ceiling is not None and panel.median > ceiling + SUSPICIOUSLY_HIGH:
        flags.append("scores well above the full profile: check for keyword stuffing")
    if panel.disagree:
        flags.append("graders disagree")

    if meets:
        nxt = "This version reaches the profile's level. Finish with save_card."
    elif left > 0:
        nxt = (f"Below the profile's level. Call tailor_resume with feedback_from={args.version} to use the "
               f"graders' fixes ({left} version{'s' if left != 1 else ''} left), or accept it with save_card.")
    else:
        nxt = "No rewrites left. Finish with save_card; the best version is chosen automatically."
    return {
        "version": args.version,
        "resume_grade": panel.brief(),
        "profile_rating": ceiling,
        "meets_profile_level": meets,
        "rule": f"accepted when median >= profile rating - {margin}",
        "flags": flags,
        "versions_left": left,
        "next": nxt,
    }


def requires(state: RunState, args: Args) -> str | None:
    if reason := versions.exists(state, args.version):
        return reason
    check = state.versions[args.version].get("check")
    if check is None:
        return f"v{args.version} has not been checked. Call check_pdf with version={args.version} first."
    if not check["passed"]:
        return (f"v{args.version} failed the PDF check ({check['issues'][0][:120]}). "
                f"Call tailor_resume with feedback_from={args.version}.")
    return None


TOOL = Tool(
    name="grade_resume",
    description="Grade a finished resume (one page, checked) with the 3-model panel, on the same rubric as "
                "rate_profile. Says whether it reaches the profile's level and what to improve.",
    run=run, args=Args, requires=requires,
)
