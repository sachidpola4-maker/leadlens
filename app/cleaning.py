"""Clean a raw lead list.

Lead lists exported from LinkedIn or bought from a vendor are messy: stray
spaces, mixed-case emails, broken addresses, and the same person listed twice.
These functions fix what can be fixed and report what was thrown out.

Everything here is a plain function with no database or web code, so each
rule can be tested by itself.
"""

import re
from dataclasses import dataclass, field

FIELDS = ["name", "email", "company", "title", "industry", "description"]

# Simple shape check: something@something.tld, no spaces. It does not prove
# the mailbox exists (only sending a message can), it just catches typos.
EMAIL_PATTERN = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$")

# Words that don't change which company it is: "Acme Inc." and "ACME" match.
COMPANY_SUFFIXES = {"inc", "llc", "ltd", "co", "corp", "corporation", "company", "group"}


@dataclass
class CleanReport:
    leads: list[dict] = field(default_factory=list)   # rows that survived
    invalid_email: int = 0
    duplicates: int = 0
    missing_name: int = 0

    @property
    def kept(self) -> int:
        return len(self.leads)

    def summary(self) -> dict:
        return {
            "kept": self.kept,
            "invalid_email": self.invalid_email,
            "duplicates": self.duplicates,
            "missing_name": self.missing_name,
        }


def normalize_email(raw: str) -> str:
    return raw.strip().lower()


def is_valid_email(email: str) -> bool:
    return bool(EMAIL_PATTERN.match(email)) and ".." not in email


def normalize_name(raw: str) -> str:
    """'  jANE   doe ' -> 'Jane Doe'"""
    return " ".join(part.capitalize() for part in raw.split())


def company_key(raw: str) -> str:
    """A comparison key for company names, not for display.

    'Acme, Inc.' and 'ACME' both become 'acme'.
    """
    words = re.sub(r"[^a-z0-9 ]", " ", raw.lower()).split()
    kept = [word for word in words if word not in COMPANY_SUFFIXES]
    return " ".join(kept or words)


def clean_row(row: dict) -> dict:
    """Tidy one row. Header names are matched without caring about case."""
    lowered = {str(key).strip().lower(): (value or "") for key, value in row.items() if key}
    lead = {name: " ".join(str(lowered.get(name, "")).split()) for name in FIELDS}
    lead["email"] = normalize_email(lead["email"])
    lead["name"] = normalize_name(lead["name"])
    return lead


def person_key(name: str, company: str) -> tuple[str, str]:
    """Identifies one person at one company, however the row was typed."""
    return (name.lower(), company_key(company))


def clean_leads(
    rows: list[dict],
    already_seen_emails: set[str] | None = None,
    already_seen_people: set[tuple[str, str]] | None = None,
) -> CleanReport:
    """Clean a whole list and drop rows that can't be used.

    A row is a duplicate if its email was already seen, or if the same person
    name at the same company appears twice under different emails. "Already
    seen" covers both earlier rows in this file and leads already saved in
    the database, which the caller passes in.
    """
    report = CleanReport()
    seen_emails = set(already_seen_emails or ())
    seen_people = set(already_seen_people or ())

    for row in rows:
        lead = clean_row(row)

        if not lead["name"]:
            report.missing_name += 1
            continue
        if not is_valid_email(lead["email"]):
            report.invalid_email += 1
            continue

        person = person_key(lead["name"], lead["company"])
        same_person = bool(lead["company"]) and person in seen_people
        if lead["email"] in seen_emails or same_person:
            report.duplicates += 1
            continue

        seen_emails.add(lead["email"])
        seen_people.add(person)
        report.leads.append(lead)

    return report
