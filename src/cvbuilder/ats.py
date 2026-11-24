"""Rule-based ATS keyword scorer.

Applicant tracking systems (ATS) and recruiters scan a CV for the terms a job ad uses.
This module pulls the key terms out of a job ad, checks which ones the CV contains and
reports coverage. It uses no AI, so it is free, fast, offline and gives the same answer
every time.

Terms come from three places:
  1. a lexicon of common skills, tools and methods (data/ats_lexicon.json, extendable)
  2. acronyms in the ad (SQL, CRM, API)
  3. tool-style names in the ad (HubSpot, GitHub, n8n, PowerPoint)
You can also pass your own list of terms, which replaces automatic extraction.

Coverage is a guide for tailoring, not a verdict: only add a missing term to a CV when
the person really has that experience.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from importlib import resources

ACRONYM_STOPLIST = {
    "A",
    "I",
    "US",
    "USA",
    "UK",
    "EU",
    "EST",
    "PST",
    "GMT",
    "UTC",
    "EAT",
    "CV",
    "OK",
    "AM",
    "PM",
    "ETC",
    "FAQ",
    "LATAM",
    "EMEA",
    "APAC",
    "INC",
    "LLC",
    "LTD",
    "HR",
    "PTO",
    "WFH",
    "DEI",
    "EEO",
    "ID",
    "AND",
    "OR",
}


@dataclass
class ATSResult:
    terms: list[str]
    matched: list[str]
    missing: list[str]

    @property
    def coverage(self) -> float:
        return round(100 * len(self.matched) / len(self.terms), 1) if self.terms else 0.0

    def to_text(self) -> str:
        lines = [f"ATS keyword coverage: {len(self.matched)} of {len(self.terms)} terms ({self.coverage}%)", ""]
        lines.append("Matched: " + (", ".join(self.matched) or "none"))
        lines.append("Missing: " + (", ".join(self.missing) or "none"))
        lines += ["", "Add a missing term only where the CV owner genuinely has that experience."]
        return "\n".join(lines)


def load_lexicon() -> list[str]:
    raw = (resources.files("cvbuilder") / "data" / "ats_lexicon.json").read_text(encoding="utf-8")
    return [t for group in json.loads(raw).values() for t in group]


def _pattern(term: str) -> re.Pattern:
    """Whole-word, case-insensitive match that tolerates a plural 's' and hyphen/space variants."""
    term = term.strip()
    if len(term) > 4 and term.lower().endswith("s") and not term.lower().endswith("ss"):
        term = term[:-1]  # "dashboards" also matches "dashboard"
    parts = [re.escape(p) for p in re.split(r"[\s\-]+", term)]
    body = r"[\s\-]+".join(parts)
    return re.compile(rf"(?<![A-Za-z0-9]){body}(?:s|es)?(?![A-Za-z0-9])", re.I)


def contains(text: str, term: str) -> bool:
    return bool(_pattern(term).search(text))


def extract_terms(job_text: str, lexicon: list[str] | None = None) -> list[str]:
    """Key terms in a job ad, de-duplicated case-insensitively, in order of first appearance."""
    lexicon = lexicon if lexicon is not None else load_lexicon()
    found: dict[str, tuple[int, str]] = {}

    def add(term: str, pos: int) -> None:
        key = term.lower()
        if key not in found or pos < found[key][0]:
            found[key] = (pos, term)

    for term in lexicon:
        m = _pattern(term).search(job_text)
        if m:
            add(term, m.start())
    for m in re.finditer(r"(?<![A-Za-z])([A-Z][A-Z0-9&]{1,5})s?(?![A-Za-z])", job_text):
        if m.group(1) not in ACRONYM_STOPLIST:
            add(m.group(1), m.start())
    # tool-style names: inner capitals (HubSpot, GitHub, PowerPoint) or letters mixed with digits (n8n)
    for m in re.finditer(r"\b([A-Za-z]*[a-z][A-Z][A-Za-z]*|[A-Za-z]+\d+[A-Za-z]*)\b", job_text):
        add(m.group(1), m.start())
    # drop a term that only appears as part of a longer found term ("BI" inside "Power BI")
    terms = [t for _, t in sorted(found.values())]
    return [
        t
        for t in terms
        if not any(
            t.lower() != o.lower()
            and contains(o, t)
            and len(_pattern(t).findall(job_text)) <= len(_pattern(o).findall(job_text))
            for o in terms
        )
    ]


def score(cv_text: str, job_text: str, terms: list[str] | None = None) -> ATSResult:
    """Score a CV's coverage of a job ad's key terms. Pass `terms` to use your own list."""
    terms = terms or extract_terms(job_text)
    matched = [t for t in terms if contains(cv_text, t)]
    missing = [t for t in terms if t not in matched]
    return ATSResult(terms=terms, matched=matched, missing=missing)
