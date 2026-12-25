"""Render a Resume to PDF: fill the LaTeX template, then compile it with Tectonic."""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from io import BytesIO
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from pypdf import PdfReader

from ascend.resume import Resume

ROOT = Path(__file__).resolve().parent.parent
COMPILE_TIMEOUT_S = 300  # the first run downloads LaTeX packages

_LATEX = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
    "`": r"\textasciigrave{}",
    '"': r"\textquotedbl{}",
    "-": "-{}",  # stops "--" turning into a dash
    "[": "{[}",  # stops "\item [x]" being read as a label
    "]": "{]}",
}


class RenderError(Exception):
    pass


class Latex(str):
    """Text that is already safe LaTeX and must not be escaped again."""


def escape(text: str) -> Latex:
    text = " ".join(text.split())
    return Latex("".join(_LATEX.get(c, c) for c in text))


def escape_url(url: str) -> Latex:
    url = url.replace("(", "%28").replace(")", "%29")  # parentheses delimit strings in PDF
    return Latex(re.sub(r"[%#&]", lambda m: "\\" + m.group(), url))


def _finalize(value):
    """Runs on every value the template prints, so escaping cannot be forgotten."""
    if isinstance(value, Latex):
        return value
    if isinstance(value, str):
        return escape(value)
    raise TypeError(f"Template tried to print a {type(value).__name__}")


_env = Environment(
    loader=FileSystemLoader(ROOT / "templates"),
    block_start_string="((*",
    block_end_string="*))",
    variable_start_string="(((",
    variable_end_string=")))",
    comment_start_string="((=",
    comment_end_string="=))",
    trim_blocks=True,
    lstrip_blocks=True,
    undefined=StrictUndefined,
    finalize=_finalize,
    autoescape=False,
)
_env.filters["url"] = escape_url


def to_latex(resume: Resume) -> str:
    return _env.get_template("resume.tex.j2").render(r=resume)


def find_tectonic() -> str:
    exe = "tectonic.exe" if os.name == "nt" else "tectonic"
    local = ROOT / ".tools" / "tectonic" / exe
    path = os.environ.get("TECTONIC") or (str(local) if local.exists() else shutil.which("tectonic"))
    if not path:
        raise RenderError("Tectonic not found. See the setup steps in README.md.")
    return path


def compile_pdf(latex: str) -> bytes:
    return compile_with_log(latex)[0]


def compile_with_log(latex: str) -> tuple[bytes, str]:
    """Compile LaTeX; return the PDF and the LaTeX log (checked later for overfull lines)."""
    with tempfile.TemporaryDirectory(prefix="ascend-") as tmp:
        (Path(tmp) / "resume.tex").write_text(latex, encoding="utf-8")
        try:
            result = subprocess.run(
                [find_tectonic(), "-X", "compile", "--untrusted", "--keep-logs", "resume.tex"],
                cwd=tmp, capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=COMPILE_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired as e:
            raise RenderError(f"LaTeX took longer than {COMPILE_TIMEOUT_S} s.") from e
        if result.returncode != 0:
            errors = [line for line in result.stderr.splitlines() if line.startswith("error")]
            raise RenderError("LaTeX failed: " + ("\n".join(errors) or result.stderr[-1000:]))
        log = (Path(tmp) / "resume.log").read_text(encoding="utf-8", errors="replace")
        missing = sorted(set(re.findall(r"Missing character: There is no (\S+)", log)))
        if missing:  # LaTeX would silently leave these out of the PDF
            raise RenderError(f"The resume font has no glyph for: {' '.join(missing)}")
        return (Path(tmp) / "resume.pdf").read_bytes(), log


def render(resume: Resume) -> bytes:
    return compile_pdf(to_latex(resume))


def render_with_log(resume: Resume) -> tuple[bytes, str]:
    return compile_with_log(to_latex(resume))


def page_count(pdf: bytes) -> int:
    return len(PdfReader(BytesIO(pdf)).pages)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render a resume JSON file to PDF.")
    parser.add_argument("resume", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    resume = Resume.model_validate_json(args.resume.read_text(encoding="utf-8"))
    try:
        pdf = render(resume)
    except RenderError as e:
        print(e, file=sys.stderr)
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(pdf)
    print(f"{args.output}: {page_count(pdf)} page(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
