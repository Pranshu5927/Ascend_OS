"""Remove phone numbers and email addresses from text that will be published (run logs).

Your own contact details are removed by exact value (any spacing), everyone else's by pattern.
Long digit runs without separators, such as job IDs in URLs, are left alone.
"""

import json
import re
from functools import lru_cache

from ascend.config import get_settings

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# A phone number: optional +country code, then digit groups split by spaces, dots, dashes or
# brackets; 8 to 15 digits in all. Needs a '+' or at least one separator, so IDs are not hit.
PHONE = re.compile(r"(?<![\w/=?&.-])(?:\+\d{1,3}[\s.-]?)?(?:\(\d{1,4}\)[\s.-]?)?\d{2,5}(?:[\s.-]\d{2,5}){1,4}(?![\w/-])")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")  # 2026-12-25 is a date, not a phone number
PLAIN_INTL = re.compile(r"(?<![\w/=?&.-])\+\d{8,15}(?!\w)")


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


@lru_cache
def own_contact() -> tuple[str | None, str | None]:
    """Phone and email from the private resume, if present."""
    path = get_settings().private_dir / "resume.json"
    if not path.exists():
        return None, None
    contact = json.loads(path.read_text(encoding="utf-8")).get("contact", {})
    return contact.get("phone"), contact.get("email")


def redact(text: str, phone: str | None = None, email: str | None = None) -> str:
    if phone is None and email is None:
        phone, email = own_contact()
    if email:
        text = re.sub(re.escape(email), "[EMAIL]", text, flags=re.I)
    if phone and len(digits := _digits(phone)) >= 6:
        spaced = r"[\s().+-]*".join(re.escape(d) for d in digits[-10:])  # match any formatting
        text = re.sub(r"(?:\+?\d{1,3}[\s.-]*)?" + spaced, "[PHONE]", text)
    text = EMAIL.sub("[EMAIL]", text)

    def phone_or_not(m: re.Match) -> str:
        n = len(_digits(m.group()))
        return "[PHONE]" if 8 <= n <= 15 and not ISO_DATE.fullmatch(m.group()) else m.group()

    text = PLAIN_INTL.sub(phone_or_not, text)
    return PHONE.sub(phone_or_not, text)


def find_contacts(text: str) -> list[str]:
    """What redact() would remove; used by the test that guards the committed logs."""
    hits = EMAIL.findall(text)
    hits += [m.group() for m in PHONE.finditer(text)
             if 8 <= len(_digits(m.group())) <= 15 and not ISO_DATE.fullmatch(m.group())]
    hits += [m.group() for m in PLAIN_INTL.finditer(text)]
    return hits
