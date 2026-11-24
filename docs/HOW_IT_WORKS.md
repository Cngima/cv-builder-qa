# How cvbuilder works (plain-English walkthrough)

Use this to explain the project in an interview. Each section answers a question an interviewer is likely to ask.

## "What problem does it solve?"

In my CV business, every CV must follow the same layout and avoid the same recurring mistakes: generic phrases, personal data, unexplained acronyms, numbers dropped from the client's original CV. Doing that by hand on every document is slow and easy to get wrong. cvbuilder makes the layout automatic and turns the checklist into code.

## "Walk me through what happens when you build a CV"

1. **The spec.** All the content goes into one JSON file: name, contacts, profile, competencies, skills and sections. Content and layout are kept separate, so writing never touches formatting.
2. **Validation.** Before anything is built, the spec is checked against a JSON Schema (`schema.py`). A missing field or a wrong section type produces a clear list like `sections/0/entries/0: 'roles' is a required property`, instead of a broken document.
3. **Building.** `builder.py` writes the document's XML directly. A .docx file is a zip of XML files, and the main one, `word/document.xml`, describes every paragraph, run of text, colour and table. The builder has one small function per element (heading, bullet, role header, competencies grid) and puts them together in a fixed order on top of an empty base template. Because nothing is copied from an older CV, the layout cannot drift.
4. **PDF.** If LibreOffice is installed, `pdf.py` converts the .docx to PDF in headless mode (no window opens) and counts the pages.

The cover letter uses python-docx instead, because a letter is simple paragraphs and doesn't need the custom grid or role layout.

## "How do the quality checks work?"

`qa.py` reads the built document back as text, the same way a reader would see it, and runs each check:

- **Phrase and personal-data checks** use lists and regular expressions from `qa_config.json`. Adding a rule means editing the config, not the code.
- **Acronym check** finds every run of capital letters and checks whether it appears in brackets after its full form, and whether that happens before or after its first use.
- **Repetition checks** split text into overlapping word sequences ("shingles") of six words. If the profile and an experience bullet share one, the profile is repeating the work history. The letter-versus-CV check does the same with ten-word sequences.
- **Fidelity** extracts every figure, percentage and year from the original CV and lists the ones missing from the new one, so a rewrite never silently drops an achievement.

The checker only reports. It never edits a document, so a person always makes the final call.

## "How do the checks get better over time?"

Through the learning loop in `learning.py`. After every round of edits, I log a lesson: what was changed, why, what to do differently, and a few tags. If the lesson suggests a rule, it's added to the rules register as *proposed*, with the lesson attached as evidence.

Once a month, `cvbuilder review` reads the lessons and the recorded QA runs and reports:

- rules that were broken in two or more QA runs (a sign the drafting habit needs fixing, not just the check),
- acronyms that keep being flagged, which may belong on the allowed list,
- tags that keep recurring in lessons with no rule covering them,
- proposed rules still waiting for a decision, flagging any older than 30 days.

The review only reports. A person approves or rejects each rule with a reason, and that decision goes into a decision log. If an approved rule can be checked automatically (a banned phrase, a personal-data pattern, an allowed acronym), approval writes it into the workspace's `qa_config.json`. From the next QA run it is enforced, and the report cites its rule ID. Retiring a rule removes its check again.

This is the same pattern as human-in-the-loop improvement for AI systems: observe the errors, find the patterns, let a person decide, then make the fix systematic and traceable.

## "Why is the ATS scorer not using AI?"

Keyword coverage is a matching problem, and rules do it well: they're free, run offline and give the same answer every time, which makes them easy to test. The scorer:

1. Pulls terms from the job ad from three sources: a lexicon of common skills and tools, acronyms, and tool-style names with inner capitals or digits (HubSpot, n8n).
2. Removes terms that only appear inside a longer one ("BI" inside "Power BI").
3. Matches each term in the CV as a whole word, case-insensitive, allowing plurals and hyphen or space variants.

The limit is that it matches words, not meaning. Semantic matching would need embeddings or an AI model, and that's a deliberate next step in my job application agent project, where retrieval is grounded in a profile of real experience.

## "How do you know it works?"

There are 55 automated tests (`tests/`). Each QA rule has a test that injects the exact problem into a clean example CV and checks that it is caught. There are also tests for schema errors, document structure, the CLI, ATS extraction edge cases (plurals, whole-word matching, stoplisted acronyms), page counts, and the learning loop: rule IDs, approval adding a check, retirement removing it, invalid decisions refused, and the monthly review staying read-only. GitHub Actions runs the tests and a lint check on every push.

## "What would you improve next?"

- Semantic keyword matching, so "supplier follow-up" can count towards "vendor management".
- A small web form so non-technical writers can fill in a spec without editing JSON.
- Reading an existing CV (.docx or PDF) into a draft spec automatically.
