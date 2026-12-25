import json
import re

import pytest

from ascend import scrape
from ascend.scrape import ScrapeError, check_url, find_jobposting, get_posting, jobposting_text

DESCRIPTION = "<p>We are hiring.</p><ul><li>3+ years of Python &amp; SQL</li><li>A/B testing</li></ul>" + (
    "<p>" + "Work on payments data with product teams. " * 20 + "</p>")
POSTING = {
    "@context": "https://schema.org", "@type": "JobPosting", "title": "Data Scientist",
    "hiringOrganization": {"@type": "Organization", "name": "Acme Pay"},
    "jobLocation": [{"@type": "Place", "address": {"addressLocality": "Singapore", "addressCountry": "SG"}}],
    "baseSalary": {"@type": "MonetaryAmount", "currency": "SGD",
                   "value": {"@type": "QuantitativeValue", "minValue": 7000, "maxValue": 9000, "unitText": "MONTH"}},
    "description": DESCRIPTION,
}


def page_with(ld) -> str:
    return f'<html><head><script type="application/ld+json">{json.dumps(ld)}</script></head><body>Hi</body></html>'


def test_finds_jobposting_directly_and_in_graph():
    assert find_jobposting(page_with(POSTING))["title"] == "Data Scientist"
    graph = {"@context": "https://schema.org", "@graph": [{"@type": "WebPage"}, POSTING]}
    assert find_jobposting(page_with(graph))["title"] == "Data Scientist"
    assert find_jobposting("<script type='application/ld+json'>{broken</script>") is None


def test_jobposting_text_is_readable():
    text = jobposting_text(POSTING)
    assert "Company: Acme Pay" in text and "Location: Singapore, SG" in text
    assert "- 3+ years of Python & SQL" in text and "7000" in text and "<p>" not in text


@pytest.mark.parametrize("url, message", [
    ("ftp://example.com/job", "not an http(s) URL"),
    ("careers.acme.com/job", "not an http(s) URL"),
    ("http://localhost:8000/admin", "private or local address"),
    ("http://127.0.0.1/", "private or local address"),
    ("http://169.254.169.254/latest/meta-data", "private or local address"),
    ("http://10.0.0.5/", "private or local address"),
])
def test_only_public_urls(url, message):
    with pytest.raises(ScrapeError, match=re.escape(message)):
        check_url(url)


def test_order_jsonld_then_text_then_browser(monkeypatch):
    monkeypatch.setattr(scrape, "fetch", lambda url: (url, page_with(POSTING)))
    assert get_posting("https://acme.example/job").method == "jsonld"

    article = "<html><body><article><h1>Data Scientist</h1>" + "<p>Build models for payments. </p>" * 60 + "</article></body></html>"
    monkeypatch.setattr(scrape, "fetch", lambda url: (url, article))
    assert get_posting("https://acme.example/job").method == "text"

    monkeypatch.setattr(scrape, "fetch", lambda url: (url, "<html><body><div id=app></div></body></html>"))
    monkeypatch.setattr(scrape, "browser_html", lambda url: page_with(POSTING))
    assert get_posting("https://acme.example/job").method == "browser-jsonld"

    monkeypatch.setattr(scrape, "browser_html", lambda url: "<html><body>Loading</body></html>")
    with pytest.raises(ScrapeError, match="paste the JD text"):
        get_posting("https://acme.example/job")
