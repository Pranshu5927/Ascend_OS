"""Tool: check a rendered PDF: one page, every line present, nothing running past the margin.

Also saves a PNG preview of page 1 for the dashboard.
"""

import json
import re
import unicodedata
from io import BytesIO

from pydantic import BaseModel, ConfigDict, Field
from pypdf import PdfReader

from ascend.agent.state import RunState
from ascend.tools import versions
from ascend.tools.registry import Tool
from ascend.tools.validate_resume import claims

OVERFULL_PT = 1.0  # TeX reports tiny overflows that nobody can see
BOTTOM_MARGIN_PCT = 4  # the template's bottom margin, as a share of the page height


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(description="A rendered resume version")


def squash(text: str) -> str:
    """Letters and digits only, so line breaks, hyphenation, ligatures and separators do not matter."""
    return "".join(c for c in unicodedata.normalize("NFKC", text).lower() if c.isalnum())


def overfull(log: str) -> list[str]:
    out = []
    lines = log.splitlines()
    for i, line in enumerate(lines):
        m = re.search(r"Overfull \\hbox \((\d+(?:\.\d+)?)pt too wide\)", line)
        if m and float(m.group(1)) > OVERFULL_PT:
            near = re.sub(r"\\[A-Za-z0-9/.]+|[\[\]]", "", lines[i + 1] if i + 1 < len(lines) else "").strip()
            out.append(f"a line runs {m.group(1)}pt past the margin" + (f" near '{near[:60]}'" if near else ""))
    return out


def space_left_pct(page) -> int | None:
    """How much of the page below the last line of text is empty, as a percentage of its height."""
    ys: list[float] = []

    def visit(text, cm, tm, _font, _size):
        if text.strip():
            ys.append(tm[4] * cm[1] + tm[5] * cm[3] + cm[5])

    try:
        page.extract_text(visitor_text=visit)
        height = float(page.mediabox.height)
    except Exception:
        return None
    if not ys:
        return None
    return max(0, round(min(ys) / height * 100) - BOTTOM_MARGIN_PCT)


def preview(pdf: bytes, path) -> str | None:
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(pdf)
        doc[0].render(scale=1.6).to_pil().save(path)
        doc.close()
        return str(path)
    except Exception:  # the preview is a convenience; never fail the check over it
        return None


def run(args: Args, state: RunState) -> dict:
    v = state.versions[args.version]
    pdf_path = v["pdf"]["path"]
    pdf = open(pdf_path, "rb").read()
    reader = PdfReader(BytesIO(pdf))
    pages = [p.extract_text() or "" for p in reader.pages]
    text = "\n".join(pages)
    issues: list[str] = []

    if len(pages) > 1:
        spill = sum(1 for line in "\n".join(pages[1:]).splitlines() if line.strip())
        issues.append(f"The resume is {len(pages)} pages; about {spill} lines spill onto page 2. Cut at least that "
                      "much: drop the least relevant bullet, project or detail lines, or shorten long lines.")
    flat = squash(text)
    resume = v["resume"]
    lines = [(p, t) for p, t, _ in claims(resume)]
    lines += [(f"skills[{i}]", item) for i, g in enumerate(resume.skills) for item in g.items]
    missing = [p for p, t in lines if squash(t) not in flat]
    if missing:
        issues.append(f"Text missing or garbled in the PDF: {', '.join(missing[:5])}. Avoid unusual characters "
                      "in these lines.")
    issues += [f"Overfull line: {x}. Shorten that line." for x in overfull(v["pdf"]["log"])]

    space = space_left_pct(reader.pages[0]) if len(pages) == 1 else 0
    png = preview(pdf, pdf_path.replace(".pdf", ".png"))
    passed = not issues
    v["check"] = {"passed": passed, "pages": len(pages), "issues": issues, "space_left_pct": space,
                  "missing": missing, "text": text, "preview": png}
    saved = {k: v["check"][k] for k in ("passed", "pages", "issues", "space_left_pct", "missing")}
    versions.save(state, args.version, pdf_check=json.loads(json.dumps(saved)), preview_path=png)

    return {
        "version": args.version, "passed": passed, "pages": len(pages), "issues": issues,
        "space_left_pct": space,
        "next": f"Call grade_resume with version={args.version}." if passed else
                f"Call tailor_resume with feedback_from={args.version} to fix the layout.",
    }


def requires(state: RunState, args: Args) -> str | None:
    if reason := versions.exists(state, args.version):
        return reason
    if "pdf" not in state.versions[args.version]:
        return f"v{args.version} has not been rendered. Call render_pdf with version={args.version} first."
    return None


TOOL = Tool(
    name="check_pdf",
    description="Check a rendered resume PDF: exactly one page, every line present in the PDF text, no line "
                "past the margin. Returns problems to fix and how much of the page is still empty.",
    run=run, args=Args, requires=requires,
)
