# cvbuilder: house-style CVs from JSON, with automatic quality checks

[![CI](https://github.com/Cngima/cv-builder-qa/actions/workflows/ci.yml/badge.svg)](https://github.com/Cngima/cv-builder-qa/actions/workflows/ci.yml)

A small Python tool that turns a structured JSON spec into a polished Word CV or cover letter, then checks the result the way an experienced editor would: banned phrases, personal data, unexplained acronyms, repeated wording, page count, facts lost from the original CV, and keyword coverage against a job ad.

I built it for **Lynn Resumes**, my CV writing business in Kenya. After more than 400 CVs since 2022, the two things that cost the most time were keeping every document in exactly the same layout and catching the same mistakes over and over. This tool does both, so editing time goes into the content.

![Example CV built by cvbuilder](docs/images/example-cv-1.png)

*Page 1 of the example CV for a fictional candidate ([full PDF](examples/output/)). Every name and number in the examples is invented.*

## What it does

| Command | What it does |
|---|---|
| `cvbuilder build spec.json --pdf` | Builds a CV in the house layout: three-colour palette, competencies grid, per-role Key Achievements, grey role separators, clickable LinkedIn link. Optional PDF export. |
| `cvbuilder letter spec.json --pdf` | Builds a plain, formal one-page cover letter. |
| `cvbuilder validate spec.json` | Checks a spec against its JSON Schema and lists every problem, before anything is built. |
| `cvbuilder qa --cv cv.docx --letter letter.docx` | Runs the quality checks below and prints a report (`--out` saves it, `--strict` fails on any issue). |
| `cvbuilder ats --cv cv.docx --job job.txt` | Scores the CV's coverage of the job ad's key terms and lists what is matched and missing. |

## Quality checks

| Check | Catches |
|---|---|
| Em dashes | A punctuation habit clients asked us to avoid |
| Banned phrases | Generic openers ("results-driven", "team player"), obvious AI phrasing, cover letter lines that point out a gap |
| Personal data | ID numbers, date of birth, marital status, postal addresses |
| Acronyms | Acronyms never spelled out, or used before they are spelled out |
| Page count | CVs outside the allowed range, cover letters longer than one page |
| Profile repeats experience | Six or more words copied between the profile and the work history |
| Letter copies CV | Ten or more words copied from the CV into the cover letter |
| Fidelity | Figures and years in the original CV that went missing in the rewrite |
| Unconfirmed facts | Facts listed as "Unconfirmed" in a notes file that still appear in the documents |

The rules live in [`qa_config.json`](src/cvbuilder/data/qa_config.json), so adding a banned phrase or an allowed acronym is a config change, not a code change.

## ATS keyword scoring

Applicant tracking systems and recruiters scan for the terms a job ad uses. The scorer pulls key terms from the ad (a lexicon of skills and tools, acronyms, and tool-style names like HubSpot or n8n), then reports coverage:

```
$ cvbuilder ats --cv "examples/output/Amina Wanjiru_CV_Operations Coordinator_2026.docx" --job examples/job_ad_operations_coordinator.txt
ATS keyword coverage: 16 of 24 terms (66.7%)

Matched: operations, KPI, dashboards, Power BI, Excel, process mapping, workflow automation, Zapier, ...
Missing: cross-functional, customer service, Make.com, vendor management, compliance, ERP, SAP, SQL
```

It is deliberately rule-based: free, offline and repeatable. The score guides tailoring; a missing term is only added where the person genuinely has that experience.

## Quick start

Requires Python 3.10+. [LibreOffice](https://www.libreoffice.org/) is optional and only needed for PDF export and page counting.

```bash
git clone https://github.com/Cngima/cv-builder-qa.git
cd cv-builder-qa
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"

cvbuilder build examples/amina_cv_spec.json --pdf
cvbuilder letter examples/amina_cover_letter_spec.json --pdf
cvbuilder qa --cv "examples/output/Amina Wanjiru_CV_Operations Coordinator_2026.docx" --letter "examples/output/Amina Wanjiru_Cover Letter_Operations Coordinator_2026.docx"
pytest
```

## The spec format

A CV spec is one JSON file. The full rules are in [`schema.py`](src/cvbuilder/schema.py); the [example](examples/amina_cv_spec.json) shows every field in use.

```json
{
  "name": "Amina Wanjiru",
  "tagline": "Operations Coordination  |  Process Improvement & Reporting  |  Workflow Automation",
  "contacts": ["+254 700 000 000", "amina.wanjiru@example.com", "Nairobi, Kenya"],
  "linkedin": "https://www.linkedin.com/in/example",
  "profile": "Operations coordinator with over six years in logistics ...",
  "competencies": ["Operations Coordination", "Process Mapping & Improvement", "..."],
  "skills": {"Technical Skills": ["Advanced Excel", "Zapier"], "Soft Skills": ["Prioritisation"]},
  "sections": [
    {"heading": "PROFESSIONAL EXPERIENCE", "type": "experience", "entries": [
      {"roles": [{"title": "Operations Coordinator", "company": "Savanna Parcels Ltd", "dates": "Mar 2023 – Present"}],
       "scope": "Dispatch team of 14", "function": "Dispatch operations",
       "summary": "...", "bullets": ["..."], "achievements": ["..."]}
    ]},
    {"heading": "EDUCATION", "type": "diamond", "items": [{"title": "...", "text": "..."}]},
    {"heading": "ADDITIONAL INFORMATION", "type": "leads", "items": [["Languages", "English and Kiswahili"]]}
  ]
}
```

Section types: `experience`, `diamond` (education, certifications, referees), `bullets`, `leads` (label + text), `labels` (grouped lists) and `text`.

## How it works

```mermaid
flowchart LR
    S[JSON spec] --> V{Schema<br/>validation}
    V -- problems --> E[Clear error list]
    V -- valid --> B[Builder writes<br/>WordprocessingML]
    T[Base .docx template] --> B
    B --> D[CV .docx]
    D --> P[LibreOffice<br/>PDF export]
    D --> Q[QA checks<br/>rules in qa_config.json]
    J[Job ad .txt] --> A[ATS scorer]
    D --> A
    Q --> R[QA report]
    A --> K[Coverage report]
```

The builder writes the document XML directly onto an empty template rather than editing a sample CV, so the layout cannot drift from one CV to the next. More detail in [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md).

## Project layout

```
src/cvbuilder/
  builder.py   CV layout (WordprocessingML)
  letter.py    cover letter layout (python-docx)
  schema.py    JSON Schemas and readable validation errors
  qa.py        quality checks
  ats.py       keyword extraction and coverage
  pdf.py       LibreOffice PDF export and page counting
  cli.py       the cvbuilder command
  data/        base template, QA rules, ATS lexicon
examples/      fictional specs, job ad and built outputs
tests/         pytest suite (runs in CI on every push)
```

## Limitations

- The layout is one fixed house style by design; there is no theme system.
- Page counts depend on LibreOffice's rendering, which can differ slightly from Microsoft Word.
- The ATS scorer matches words, not meaning: "supplier follow-up" does not count as "vendor management".

Built by Carol Njogu with Claude Code, from the scripts I use in my own CV business. MIT licence.
