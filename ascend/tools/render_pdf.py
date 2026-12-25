"""Tool: compile a validated resume version to PDF with LaTeX."""

from pydantic import BaseModel, ConfigDict, Field

from ascend.agent.state import RunState
from ascend.render import RenderError, page_count, render_with_log
from ascend.tools import versions
from ascend.tools.registry import Tool, ToolError


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(description="A resume version that passed validate_resume")


def resume_dir(state: RunState):
    path = state.settings.storage_dir / "resumes" / str(state.job_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def run(args: Args, state: RunState) -> dict:
    v = state.versions[args.version]
    try:
        pdf, log = render_with_log(v["resume"])
    except RenderError as e:
        v["render_error"] = str(e)
        raise ToolError(f"{e} Call tailor_resume with feedback_from={args.version}.") from e
    v.pop("render_error", None)
    path = resume_dir(state) / f"v{args.version}.pdf"
    path.write_bytes(pdf)
    pages = page_count(pdf)
    v["pdf"] = {"path": str(path), "pages": pages, "log": log}
    v.pop("check", None)  # a new PDF needs a new check
    versions.save(state, args.version, pdf_path=str(path), page_count=pages)
    return {"version": args.version, "pages": pages, "next": f"Call check_pdf with version={args.version}."}


def requires(state: RunState, args: Args) -> str | None:
    if reason := versions.exists(state, args.version):
        return reason
    validation = state.versions[args.version].get("validation")
    if validation is None:
        return f"v{args.version} has not been validated. Call validate_resume with version={args.version} first."
    if not validation["passed"]:
        n = len(versions.blocking(validation["issues"]))
        return (f"v{args.version} has not passed validation ({n} open error{'s' if n != 1 else ''}). "
                f"Call tailor_resume with feedback_from={args.version}.")
    return None


TOOL = Tool(
    name="render_pdf",
    description="Compile a validated resume version to PDF with LaTeX. Returns the page count.",
    run=run, args=Args, requires=requires,
)
