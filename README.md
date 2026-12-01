# cvbuilder: house-style CVs from JSON, with automatic quality checks

[![CI](https://github.com/Cngima/cv-builder-qa/actions/workflows/ci.yml/badge.svg)](https://github.com/Cngima/cv-builder-qa/actions/workflows/ci.yml)

A small Python tool that turns a structured JSON spec into a polished Word CV or cover letter, then checks the result the way an experienced editor would: banned phrases, personal data, unexplained acronyms, repeated wording, page count, facts lost from the original CV, and keyword coverage against a job ad.

It also runs a **learning loop**: every edit round is logged as a lesson, a monthly review finds the mistakes that keep coming back, and a rule a person approves becomes an automatic check from the next run.

I built it for **Lynn Resumes**, my CV writing business in Kenya. After more than 400 CVs since 2022, the two things that cost the most time were keeping every document in exactly the same layout and catching the same mistakes over and over. This tool does both, so editing time goes into the content.

![Example CV built by cvbuilder](docs/images/example-cv-1.png)

*Page 1 of the example CV for a fictional candidate ([full PDF](examples/output/)). Every name and number in the examples is invented.*

## What it does

| Command | What it does |
|---|---|
| `cvbuilder build spec.json --pdf` | Builds a CV in the house layout: three-colour palette, competencies grid, per-role Key Achievements, grey role separators, clickable links in the contact line and on diamond items. Optional PDF export. |
| `cvbuilder letter spec.json --pdf` | Builds a plain, formal one-page cover letter. |
| `cvbuilder validate spec.json` | Checks a spec against its JSON Schema and lists every problem, before anything is built. |
| `cvbuilder qa --cv cv.docx --letter letter.docx` | Runs the quality checks below and prints a report (`--out` saves it, `--strict` fails on any issue). |
| `cvbuilder ats --cv cv.docx --job job.txt` | Scores the CV's coverage of the job ad's key terms and lists what is matched and missing. |
| `cvbuilder lesson add ...` | Logs a lesson from an edit round, optionally proposing a rule. |
| `cvbuilder rule approve CV-005 --reason "..."` | Approves, rejects or retires a rule; logs the decision and updates the automatic checks. |
| `cvbuilder review --month 2026-11` | Monthly review: rules broken repeatedly, patterns in lessons with no rule yet, rules waiting for a decision. |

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

The rules live in [`qa_config.json`](src/cvbuilder/data/qa_config.json), so adding a banned phrase or an allowed acronym is a config change, not a code change. Every issue in a QA report names the rule it breaks (for example `U-002` for a generic opener), so each finding can be traced back to the lesson that created the rule.

## The learning loop

Automatic checks only stay useful if they keep up with the mistakes people actually make. The learning loop turns editing feedback into new checks, with a person approving every change.

```mermaid
flowchart LR
    E[Edit round] --> L[Lesson logged<br/>what changed, why, tags]
    L --> P[Proposed rule<br/>with evidence]
    Q[QA runs recorded<br/>issue by issue] --> M
    L --> M[Monthly review<br/>read-only]
    M --> P
    P --> D{Human decision<br/>approve or reject}
    D -- approved --> C[qa_config.json<br/>automatic check]
    D --> G[Decision log<br/>who, when, why]
    C --> Q
```

A workspace is a folder of plain JSON files that anyone can read and version:

| File | Holds |
|---|---|
| `rules.json` | The rules register: ID, title, rule text, status (proposed, approved, rejected, retired), the lessons behind it, and its automatic check if it has one |
| `lessons.jsonl` | One lesson per edit round: client or pseudonym, deliverable, what changed, why, the lesson and tags |
| `decisions.jsonl` | Every approve, reject and retire decision, with the date, who decided and the reason |
| `qa_history.jsonl` | Every QA run made with `--workspace`, issue by issue, with rule IDs |
| `qa_config.json` | The workspace's own automatic checks, changed only when a rule with a check is approved or retired |

```bash
cvbuilder init --workspace qa_workspace
cvbuilder lesson add --workspace qa_workspace --client "Client C" --deliverable "Cover letter" \
  --changed "Removed 'going forward' twice" --why "Filler that weakens the close" \
  --lesson "Cut filler phrases from closing paragraphs" --tags tone \
  --propose-title "No 'going forward'" --propose-text "Cut this filler phrase." --category universal \
  --auto "banned_phrase:going forward"
cvbuilder rule approve U-007 --reason "Removed in three letters this month" --by Carol --workspace qa_workspace
cvbuilder qa --cv cv.docx --workspace qa_workspace      # now flags "going forward" as U-007, and records the run
cvbuilder review --month 2026-11 --workspace qa_workspace
```

The review is read-only and never changes a rule. It reports rules broken in two or more QA runs, acronyms that keep being flagged (candidates for the allowed list), lesson tags that recur with no rule covering them, and proposed rules waiting for a decision, flagging any older than 30 days. See the [sample workspace](examples/qa_workspace/) and its [November review](examples/qa_workspace/reviews/2026-11%20Rules%20Review.md), built from fictional entries.

Real lessons often name clients, so the default `qa_workspace/` folder is git-ignored and real logs stay private.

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
    {"heading": "PROJECTS", "type": "diamond", "items": [
      {"title": "Report Bot (2026)", "text": "One line on what it does.",
       "link": {"text": "github.com/you/report-bot", "url": "https://github.com/you/report-bot"}}]},
    {"heading": "ADDITIONAL INFORMATION", "type": "leads", "items": [["Languages", "English and Kiswahili"]]}
  ]
}
```

**Links.** Any `contacts` item can be a link instead of plain text, for example
`{"text": "GitHub", "url": "https://github.com/you"}`, and any `diamond` item can carry a
`link` that is shown after its last text line. Links must start with `http://`, `https://` or
`mailto:`. The older `linkedin` field still works and adds a "LinkedIn" link after the second
contact item.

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
  learning.py  lessons, rules register, decisions, QA history, monthly review
  pdf.py       LibreOffice PDF export and page counting
  cli.py       the cvbuilder command
  data/        base template, QA rules, seed rules register, ATS lexicon
examples/      fictional specs, job ad, built outputs and a sample learning-loop workspace
tests/         pytest suite (runs in CI on every push)
```

## Limitations

- The layout is one fixed house style by design; there is no theme system.
- Page counts depend on LibreOffice's rendering, which can differ slightly from Microsoft Word.
- The ATS scorer matches words, not meaning: "supplier follow-up" does not count as "vendor management".

Built by Carol Njogu with Claude Code, from the scripts I use in my own CV business. MIT licence.
