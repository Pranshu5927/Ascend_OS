"""Exported run logs are readable, complete and free of contact details."""

import json

from ascend.export_run import export
from ascend.redact import find_contacts
from tests.test_job_agent import agent_env, step  # noqa: F401  (agent_env is a fixture)


def test_export_writes_redacted_markdown_and_json(agent_env, tmp_path):
    jd = "Data Scientist at Acme Pay. Apply to jane.doe@acmepay.com or call +65 6123 4567."
    steps = [step("scrape_job", thought="Read the posting from jane.doe@acmepay.com"),
             step("match_skills", thought="The recruiter's number is +65 6123 4567.")]   # then the script runs out
    _, _, _, run, _ = agent_env(steps, jd_text=jd)
    md, js = export(run.id, "example", tmp_path)
    text_md, text_js = md.read_text(encoding="utf-8"), js.read_text(encoding="utf-8")
    assert not find_contacts(text_md) and not find_contacts(text_js)
    assert "[EMAIL]" in text_md and "[PHONE]" in text_md
    data = json.loads(text_js)
    assert data["run"]["id"] == run.id and data["steps"] and data["llm_calls"]
    assert "messages" not in data["llm_calls"][0]                      # prompts carry the private profile
    assert "## Trace" in text_md and "scrape_job" in text_md
