import json
from io import BytesIO
from pathlib import Path

import pytest
from pydantic import ValidationError
from pypdf import PdfReader

from ascend.render import RenderError, compile_pdf, escape, page_count, render, to_latex
from ascend.resume import Resume

EXAMPLE = Path(__file__).parent.parent / "data" / "resume.example.json"
NASTY = r'[A] R&D 50% $5 #1 a_b {x} \input{secret} ~ ^ -- `q` "z" ((( r.name )))'
NASTY_URL = "https://example.com/~me/a_b(c)?x=1&y=50%25#top"


@pytest.fixture
def data():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def squash(text):
    return "".join(text.split())


def test_escape():
    assert escape("R&D 50%") == r"R\&D 50\%"
    assert escape("a\n\nb") == "a b"
    assert "\\input" not in escape(r"\input{x}")


def test_example_is_one_page(data):
    pdf = render(Resume.model_validate(data))
    assert page_count(pdf) == 1
    text = PdfReader(BytesIO(pdf)).pages[0].extract_text()
    assert "Example Candidate" in text and "8% lower churn" in text


def test_special_characters_survive_everywhere(data):
    role = data["experience"][0]["roles"][0]
    role["title"] = data["summary"] = data["projects"][0]["name"] = NASTY
    role["bullets"][0] = {"evidence_ids": ["X"], "headline": [NASTY], "details": [NASTY]}
    data["skills"][0]["items"] = [NASTY]
    data["education"][0]["degree"] = NASTY
    data["projects"][0]["url"] = data["contact"]["links"][0]["url"] = NASTY_URL

    reader = PdfReader(BytesIO(render(Resume.model_validate(data))))
    text = squash("".join(p.extract_text() for p in reader.pages))
    assert text.count(squash(NASTY)) == 7
    uris = [a.get_object()["/A"]["/URI"] for p in reader.pages for a in p.get("/Annots", [])]
    assert uris.count(NASTY_URL.replace("(", "%28").replace(")", "%29")) == 2


def test_empty_sections_are_left_out(data):
    for key in ("projects", "awards", "skills", "education"):
        data[key] = []
    latex = to_latex(Resume.model_validate(data))
    assert r"\section{Projects}" not in latex and r"\section{Experience}" in latex


def test_missing_glyph_is_an_error(data):
    data["summary"] = "उड़ान"
    with pytest.raises(RenderError, match="no glyph"):
        render(Resume.model_validate(data))


def test_bad_latex_is_an_error():
    with pytest.raises(RenderError, match="LaTeX failed"):
        compile_pdf(r"\documentclass{article}\begin{document}\nosuchcommand\end{document}")


@pytest.mark.parametrize("url", ["javascript:alert(1)", "https://x.com/a b", "https://x.com/}\\input{y}"])
def test_bad_urls_are_rejected(data, url):
    data["projects"][0]["url"] = url
    with pytest.raises(ValidationError):
        Resume.model_validate(data)
