from pathlib import Path

import pytest

from ascend.redact import find_contacts, redact

ROOT = Path(__file__).resolve().parent.parent
ME = {"phone": "+91 98765 43210", "email": "me.person@gmail.com"}


@pytest.mark.parametrize("text, expected", [
    ("Call +91 98765 43210 now", "Call [PHONE] now"),
    ("Call 9876543210 now", "Call [PHONE] now"),                  # own number, no formatting
    ("Call +91-98765-43210", "Call [PHONE]"),
    ("Mail ME.Person@gmail.com", "Mail [EMAIL]"),
    ("Recruiter: jane@grab.com, +65 6123 4567", "Recruiter: [EMAIL], [PHONE]"),
    ("US office (415) 555-0134", "US office [PHONE]"),
    ("+6591234567", "[PHONE]"),
])
def test_redacts(text, expected):
    assert redact(text, **ME) == expected


@pytest.mark.parametrize("text", [
    "https://www.grab.careers/en/jobs/744000162688899/data-scientist",
    "Cut churn by 8% across 1,200 users in 2024",
    "Jul 2024 - Present; 80+ models; GPT-4.1; 400+ metrics",
    "Salary SGD 96,000 - 120,000 a year",
    "Q3 2025 award; CGPA 9.06",
    '"fx_date": "2026-12-25", posted 2026-01-09',
])
def test_leaves_ordinary_text_alone(text):
    assert redact(text, **ME) == text


def test_committed_logs_contain_no_contact_details():
    logs = ROOT / "logs"
    for path in logs.rglob("*") if logs.exists() else []:
        if path.is_file() and path.suffix in {".md", ".json", ".jsonl", ".txt"}:
            hits = find_contacts(path.read_text(encoding="utf-8", errors="replace"))
            assert not hits, f"{path} contains contact details: {hits[:3]}"
