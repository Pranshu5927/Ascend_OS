"""Fetch a job posting from a company careers page.

Order: schema.org JobPosting in JSON-LD (most career sites embed one) -> main page text ->
the same in a headless browser, for pages built by JavaScript. Only public addresses are fetched.
"""

import html as html_lib
import ipaddress
import json
import re
import socket
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

MAX_BYTES = 2_000_000
TIMEOUT_S = 15
MIN_TEXT_CHARS = 500
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/161.0 Safari/537.36")


class ScrapeError(Exception):
    """The message says what went wrong and what to do instead."""


class Refused(ScrapeError):
    """The site blocked a plain request; a real browser may still get through."""


@dataclass
class Page:
    url: str
    method: str  # jsonld | text | browser-jsonld | browser-text
    text: str  # the posting as plain text
    jsonld: dict | None = None


def check_url(url: str) -> None:
    """Allow only http(s) URLs whose host resolves to public addresses (no SSRF)."""
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ScrapeError(f"'{url}' is not an http(s) URL. Give the full link, starting with https://.")
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))
    except socket.gaierror as e:
        raise ScrapeError(f"Could not resolve '{parts.hostname}'. Check the link for typos.") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ScrapeError(f"'{parts.hostname}' points to a private or local address; only public pages are allowed.")


def fetch(url: str) -> tuple[str, str]:
    """GET a page, re-checking every redirect. Returns (final_url, html)."""
    for _ in range(6):
        check_url(url)
        try:
            with httpx.stream("GET", url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en"},
                              timeout=TIMEOUT_S, follow_redirects=False) as r:
                if r.is_redirect:
                    url = str(r.next_request.url) if r.next_request else r.headers["location"]
                    continue
                if r.status_code in (401, 403):
                    raise Refused(f"The site refused access (HTTP {r.status_code}). Ask the user to paste the JD text.")
                if r.status_code == 404:
                    raise ScrapeError("The page was not found (HTTP 404). The posting may have closed; check the link.")
                if r.status_code >= 400:
                    raise ScrapeError(f"The site returned HTTP {r.status_code}. Try again later or paste the JD text.")
                body = b""
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise ScrapeError("The page is larger than 2 MB; paste the JD text instead.")
                return url, body.decode(r.encoding or "utf-8", errors="replace")
        except httpx.TimeoutException as e:
            raise ScrapeError(f"The site did not answer within {TIMEOUT_S} s. Try again or paste the JD text.") from e
        except httpx.HTTPError as e:
            raise ScrapeError(f"Could not fetch the page ({type(e).__name__}). Check the link or paste the JD text.") from e
    raise ScrapeError("Too many redirects. Open the link in a browser and copy the final address.")


def _walk(node):
    if isinstance(node, list):
        for item in node:
            yield from _walk(item)
    elif isinstance(node, dict):
        yield node
        for key in ("@graph", "mainEntity", "itemListElement"):
            if key in node:
                yield from _walk(node[key])


def find_jobposting(page_html: str) -> dict | None:
    for block in re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
                            page_html, flags=re.S | re.I):
        try:
            data = json.loads(block.strip())
        except json.JSONDecodeError:
            continue
        for node in _walk(data):
            kind = node.get("@type")
            if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
                return node
    return None


def strip_html(fragment: str) -> str:
    text = re.sub(r"<(br|/p|/li|/h\d|/div)[^>]*>", "\n", fragment, flags=re.I)
    text = re.sub(r"<li[^>]*>", "- ", text, flags=re.I)
    text = html_lib.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n\n", text)).strip()


def jobposting_text(jp: dict) -> str:
    """The JSON-LD posting as readable text, for the model and for storage."""
    def name(v):
        if isinstance(v, dict):
            return v.get("name") or ""
        return str(v or "")

    lines = [f"Title: {jp.get('title', '')}", f"Company: {name(jp.get('hiringOrganization'))}"]
    locations = jp.get("jobLocation") or []
    for loc in locations if isinstance(locations, list) else [locations]:
        addr = loc.get("address", {}) if isinstance(loc, dict) else {}
        if isinstance(addr, dict):
            parts = [addr.get("addressLocality"), addr.get("addressRegion"), name(addr.get("addressCountry"))]
            lines.append("Location: " + ", ".join(p for p in parts if p))
    if jp.get("jobLocationType"):
        lines.append(f"Location type: {jp['jobLocationType']}")
    if salary := jp.get("baseSalary"):
        lines.append(f"Salary: {json.dumps(salary, ensure_ascii=False)}")
    for key in ("employmentType", "datePosted", "validThrough", "experienceRequirements", "qualifications",
                "skills", "responsibilities"):
        if jp.get(key):
            value = jp[key]
            lines.append(f"{key}: {strip_html(value) if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}")
    lines.append("")
    lines.append(strip_html(jp.get("description", "")))
    return "\n".join(lines).strip()


def main_text(page_html: str) -> str:
    import trafilatura

    return (trafilatura.extract(page_html, include_comments=False, include_tables=True, favor_recall=True) or "").strip()


def browser_html(url: str) -> str:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    check_url(url)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                page = browser.new_page(user_agent=USER_AGENT)
                # Block requests to private addresses made by the page itself.
                page.route("**/*", lambda route: route.abort() if _private_host(route.request.url) else route.continue_())
                page.goto(url, wait_until="networkidle", timeout=30_000)
                return page.content()
            finally:
                browser.close()
    except PlaywrightError as e:
        raise ScrapeError(f"The page did not load in the browser ({str(e).splitlines()[0][:120]}). "
                          "Paste the JD text instead.") from e


def _private_host(url: str) -> bool:
    try:
        check_url(url)
        return False
    except ScrapeError:
        return True


def from_html(url: str, page_html: str, prefix: str = "") -> Page | None:
    if jp := find_jobposting(page_html):
        text = jobposting_text(jp)
        if len(text) >= MIN_TEXT_CHARS:
            return Page(url, prefix + "jsonld", text, jp)
    text = main_text(page_html)
    if len(text) >= MIN_TEXT_CHARS:
        return Page(url, prefix + "text", text)
    return None


def get_posting(url: str, use_browser: bool = True) -> Page:
    try:
        final_url, page_html = fetch(url)
    except Refused:
        if not use_browser:
            raise
        final_url, page_html = url, ""  # bot protection: go straight to the browser
    if page_html and (page := from_html(final_url, page_html)):
        return page
    if use_browser:
        if page := from_html(final_url, browser_html(final_url), prefix="browser-"):
            return page
    raise ScrapeError("The page has almost no text, even after rendering it in a browser. It may need a login "
                      "or the posting may have closed. Ask the user to paste the JD text.")
