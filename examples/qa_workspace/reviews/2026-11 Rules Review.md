# Monthly rules review: 2026-11

3 lesson(s) logged, 3 QA run(s) recorded, 1 decision(s) made this month.

## Rules broken in two or more QA runs

| Rule | Title | Issues | Runs |
|---|---|---|---|
| U-005 | Spell out acronyms on first use | 2 | 2 |
| CV-001 | The profile summarises, it does not repeat | 2 | 2 |

A rule broken again and again needs a better drafting habit or template, not only a check.

## Acronyms flagged in two or more runs

If these are widely understood in your market, propose adding them to the allowed list:

- WMS: `cvbuilder rule propose --category universal --title "Allow WMS without expansion" --text "WMS is widely understood" --auto allowed_acronym:WMS`

## Patterns in lessons with no rule yet

- **impact** came up in 2 lessons (LL-001, LL-002). Latest lesson: Put the outcome first in every bullet
  Draft: `cvbuilder rule propose --category <cv|letter|linkedin|universal> --title "..." --text "..." --evidence LL-001,LL-002`

## Proposed rules waiting for a decision

| Rule | Title | Evidence | Proposed | Automatic check | Waiting |
|---|---|---|---|---|---|
| LI-001 | Three-segment headlines | LL-004 | 2026-11-19 | no | 5 days |

Decide with `cvbuilder rule approve <ID> --reason "..."` or `cvbuilder rule reject <ID> --reason "..."`.

## Decisions this month

- 2026-11-24: U-007 approved by Carol (Removed in three letters this month)

## Lessons this month

- LL-002 (2026-11-06, CV): Put the outcome first in every bullet
- LL-003 (2026-11-12, Cover letter): Cut filler phrases from closing paragraphs
- LL-004 (2026-11-19, LinkedIn): Keep LinkedIn headlines to three segments

This review changes nothing. Every rule change needs an explicit decision.
