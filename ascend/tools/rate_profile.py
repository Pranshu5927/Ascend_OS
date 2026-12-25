"""Tool: rate the whole experience repository against the job. This is the ceiling a tailored
resume is measured against, graded by the same panel and rubric."""

from ascend.agent.state import RunState
from ascend.grading import grade
from ascend.tools.common import job_brief, need, profile, update_analysis
from ascend.tools.registry import Tool


def run(_args, state: RunState) -> dict:
    prof = profile(state)
    panel = grade(state.llm, state.settings.grader_models, "profile", prof.for_prompt(), job_brief(state),
                  purpose="rate_profile")
    state.artifacts["profile_rating"] = panel
    update_analysis(state, profile_grades=panel.grades + panel.failed, profile_median=panel.median)
    return {"profile_rating": panel.brief(),
            "meaning": "The best score a tailored resume can realistically reach for this job."}


TOOL = Tool(
    name="rate_profile",
    description="Grade the candidate's full experience repository against the job with a panel of 3 models "
                "(1-10, same rubric used later for resumes). Returns each model's score, the median, the spread "
                "and the most valuable fixes.",
    run=run,
    requires=lambda state, _args: need(state, "scrape_job", "match_skills"),
)
