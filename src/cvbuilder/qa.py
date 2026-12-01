"""Quality checks for CVs and cover letters.

Checks (the rules live in qa_config.json, so a new rule is usually a config change, not code):
  1. Em dashes anywhere
  2. Banned phrases (generic openers, obvious AI phrasing, statements that point out a gap)
  3. Personal data (ID numbers, date of birth, marital status, postal address)
  4. Acronyms used before they are spelled out, e.g. "Key Performance Indicator (KPI)"
  5. Page count (CV within limits; cover letter exactly one page)
  6. Profile repeating the experience section word for word
  7. Cover letter copying CV lines word for word
  8. Fidelity: figures and years in the original CV that went missing in the new one
  9. Facts listed as unconfirmed in a notes file that still appear in the documents

The checker reports; it never changes a document.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from . import pdf

EM_DASH = chr(0x2014)


# Rule behind each check, for checks whose rule is not written into the config value itself.
CHECK_RULES = {
    "Em dash": "U-001",
    "Acronym": "U-005",
    "Unconfirmed fact still in document": "U-006",
    "Profile repeats experience": "CV-001",
    "Repeated phrase in experience": "CV-002",
    "Fidelity": "CV-004",
    "Copies the CV word for word": "CL-003",
    ("Page count", "CV"): "CV-003",
    ("Page count", "Letter"): "CL-004",
}
RULE_PREFIX = re.compile(r"^([A-Z]{1,3}-\d{3}):\s*")


@dataclass
class Issue:
    document: str
    check: str
    detail: str
    rule_id: str | None = None


@dataclass
class QAResult:
    issues: list[Issue] = field(default_factory=list)
    info: list[str] = field(default_factory=list)

    def add(self, document: str, check: str, detail: str, rule_id: str | None = None) -> None:
        rule_id = rule_id or CHECK_RULES.get((check, document)) or CHECK_RULES.get(check)
        self.issues.append(Issue(document, check, detail, rule_id))

    def to_markdown(self) -> str:
        lines = ["# QA Report", ""] + [f"- {x}" for x in self.info] + [""]
        if not self.issues:
            lines.append("No issues found.")
        else:
            lines += [
                f"{len(self.issues)} item(s) to review:",
                "",
                "| Document | Rule | Check | Detail |",
                "|---|---|---|---|",
            ]
            lines += [
                f"| {i.document} | {i.rule_id or ''} | {i.check} | {i.detail.replace('|', '/')} |" for i in self.issues
            ]
        return "\n".join(lines) + "\n"


def load_config(path: str | None = None) -> dict:
    if path:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    return json.loads((resources.files("cvbuilder") / "data" / "qa_config.json").read_text(encoding="utf-8"))


# ---------- text extraction ----------
def docx_paragraphs(path: str) -> list[str]:
    """Paragraph and table-cell text of a .docx, in document order."""
    from docx import Document

    out = []
    for el in Document(path).element.body.iterchildren():
        tag = el.tag.split("}")[-1]
        if tag == "p":
            out.append("".join(x.text or "" for x in el.iter() if x.tag.endswith("}t")))
        elif tag == "tbl":
            for tc in el.iter():
                if tc.tag.endswith("}tc"):
                    out.append("".join(x.text or "" for x in tc.iter() if x.tag.endswith("}t")))
    return [t.strip() for t in out if t and t.strip()]


def any_text(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext == ".docx":
        return "\n".join(docx_paragraphs(path))
    if ext == ".pdf":
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    return Path(path).read_text(encoding="utf-8", errors="ignore")


def is_heading(t: str) -> bool:
    letters = re.sub(r"[^A-Za-z]", "", t)
    return 3 <= len(t) <= 60 and bool(letters) and letters.isupper() and not re.search(r"\d", t)


def split_sections(paras: list[str]) -> dict[str, list[str]]:
    secs, cur = {}, "_TOP"
    for t in paras:
        if is_heading(t):
            cur = t.strip().upper()
            secs.setdefault(cur, [])
            continue
        secs.setdefault(cur, []).append(t)
    return secs


def words(t: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", t.lower())


def shingles(t: str, n: int) -> set[str]:
    w = words(t)
    return {" ".join(w[i : i + n]) for i in range(len(w) - n + 1)}


# ---------- checks ----------
def check_common(label: str, paras: list[str], cfg: dict, res: QAResult, letter: bool = False) -> None:
    text = "\n".join(paras)
    for t in paras:
        if EM_DASH in t:
            res.add(label, "Em dash", t[:120])
    for phrase, why in cfg["banned_phrases"].items():
        if phrase.lower() in text.lower():
            m = RULE_PREFIX.match(why)
            res.add(label, "Banned phrase", f'"{phrase}" ({RULE_PREFIX.sub("", why)})', m.group(1) if m else None)
    for pat, why in cfg["personal_data_patterns"].items():
        for t in paras:
            if re.search(pat, t, re.I):
                if letter and "Box" in t and "Box" in pat:
                    continue  # a postal address is allowed in a letter's recipient block
                m = RULE_PREFIX.match(why)
                res.add(label, "Personal data", f"{RULE_PREFIX.sub('', why)}: {t[:100]}", m.group(1) if m else None)
    allowed = set(cfg["acronyms_allowed_without_expansion"])
    # Skip the name line, headings and a letter's subject line ("RE: APPLICATION FOR ...").
    body = "\n".join(t for t in paras[1:] if not is_heading(t) and not t.startswith("RE:"))
    seen = set()
    for m in re.finditer(r"(?<![A-Za-z])([A-Z][A-Z&]{1,7})(?:s)?(?![A-Za-z])", body):
        acr = m.group(1)
        if acr in seen or acr in allowed:
            continue
        seen.add(acr)
        expanded_here = body[max(0, m.start() - 1) : m.start()] == "(" and body[m.end() : m.end() + 1] == ")"
        if not expanded_here:
            if f"({acr})" in body:
                res.add(label, "Acronym", f"{acr} is used before it is spelled out")
            else:
                res.add(label, "Acronym", f"{acr} is never spelled out (or add it to the allowed list in the config)")


def check_cv_structure(paras: list[str], cfg: dict, res: QAResult) -> None:
    secs = split_sections(paras)
    profile = " ".join(secs.get("PROFESSIONAL PROFILE", []))
    exp = [t for k, v in secs.items() if "EXPERIENCE" in k for t in v]
    n = cfg["duplication_min_words"]
    if profile and exp:
        prof = shingles(profile, n)
        for t in exp:
            hit = prof & shingles(t, n)
            if hit:
                res.add("CV", "Profile repeats experience", f'"{sorted(hit)[0]}..." also in: {t[:90]}')
    counts: dict[str, set[str]] = {}
    for t in exp:
        for s in shingles(t, n + 2):
            counts.setdefault(s, set()).add(t)
    repeated = [s for s, lines in counts.items() if len(lines) > 1]
    for s in repeated[:5]:
        res.add("CV", "Repeated phrase in experience", f'"{s}" appears in {len(counts[s])} lines')


def check_letter_vs_cv(letter_paras: list[str], cv_paras: list[str], res: QAResult, n: int = 10) -> None:
    cv = set().union(*(shingles(t, n) for t in cv_paras)) if cv_paras else set()
    for t in letter_paras:
        hit = shingles(t, n) & cv
        if hit:
            res.add("Letter", "Copies the CV word for word", f'"{sorted(hit)[0]}..."')


def figures(t: str) -> set[str]:
    found = set(re.findall(r"\b\d{1,3}(?:,\d{3})+\b|\b\d+(?:\.\d+)?%|\b(?:19|20)\d{2}\b|\b\d+\+?\b", t))
    return {x for x in found if not re.fullmatch(r"0\d+|\d{6,}", x)}  # drop phone-like numbers


def check_fidelity(original_text: str, new_text: str, res: QAResult) -> None:
    phones = set(re.findall(r"\d{9,}", re.sub(r"[\s-]", "", original_text)))
    missing = [
        x for x in sorted(figures(original_text) - figures(new_text)) if len(x) > 1 and not any(x in p for p in phones)
    ]
    if missing:
        res.add("CV", "Fidelity", "Figures/years in the original but not in the new CV: " + ", ".join(missing[:30]))


def check_unconfirmed(notes_path: str, docs: list[tuple[str, list[str]]], res: QAResult) -> None:
    txt = Path(notes_path).read_text(encoding="utf-8")
    m = re.search(r"##\s*Unconfirmed[^\n]*\n(.*?)(\n##\s|\Z)", txt, re.S | re.I)
    if not m:
        return
    for line in m.group(1).splitlines():
        line = line.strip()
        if not line.startswith(("-", "*")):
            continue
        key = line.lstrip("-* ").split("|")[0].strip().strip('"')
        if not key or key.startswith("<"):
            continue
        for label, paras in docs:
            if key.lower() in "\n".join(paras).lower():
                res.add(label, "Unconfirmed fact still in document", f'"{key}" (confirm or remove)')


def run_qa(
    cv: str | None = None,
    letter: str | None = None,
    original: str | None = None,
    notes: str | None = None,
    config: str | None = None,
    measure_pages: bool = True,
) -> QAResult:
    cfg = load_config(config)
    res = QAResult()
    docs: list[tuple[str, list[str]]] = []
    cv_paras = docx_paragraphs(cv) if cv else []
    letter_paras = docx_paragraphs(letter) if letter else []
    if cv:
        docs.append(("CV", cv_paras))
        check_common("CV", cv_paras, cfg, res)
        check_cv_structure(cv_paras, cfg, res)
        if measure_pages:
            pages, (lo, hi) = pdf.page_count(cv), cfg["page_limits"]["cv"]
            res.info.append(f"CV pages: {pages if pages else 'not measured (LibreOffice not found)'}")
            if pages and not lo <= pages <= hi:
                res.add("CV", "Page count", f"{pages} pages (allowed {lo}-{hi})")
    if letter:
        docs.append(("Letter", letter_paras))
        check_common("Letter", letter_paras, cfg, res, letter=True)
        if cv_paras:
            check_letter_vs_cv(letter_paras, cv_paras, res)
        if measure_pages:
            pages, (lo, hi) = pdf.page_count(letter), cfg["page_limits"]["cover_letter"]
            res.info.append(f"Cover letter pages: {pages if pages else 'not measured (LibreOffice not found)'}")
            if pages and not lo <= pages <= hi:
                res.add("Letter", "Page count", f"{pages} pages (must be {hi})")
    if original and cv:
        check_fidelity(any_text(original), "\n".join(cv_paras), res)
    if notes and Path(notes).exists():
        check_unconfirmed(notes, docs, res)
    return res
