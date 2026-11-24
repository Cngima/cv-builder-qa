"""Command line interface: cvbuilder build | letter | validate | qa | ats."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import ats, builder, learning, letter, pdf, qa, schema

EM_DASH = chr(0x2014)


def _load_spec(path: str) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"{path} is not valid JSON: {e}") from e


def _output_path(spec: dict, spec_path: str) -> Path:
    out = Path(spec.get("output") or Path(spec_path).with_suffix(".docx").name)
    return out if out.is_absolute() else Path(spec_path).resolve().parent / out


def _check(spec: dict, kind: str) -> None:
    problems = schema.validate(spec, schema.CV_SCHEMA if kind == "cv" else schema.LETTER_SCHEMA)
    if problems:
        print(f"The {kind} spec has {len(problems)} problem(s):", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        raise SystemExit(2)


def _texts(spec: dict) -> str:
    return json.dumps(spec, ensure_ascii=False)


def _export_pdf(out: Path, max_pages: int | None = None) -> None:
    result = pdf.to_pdf(str(out))
    if not result:
        print("PDF skipped: LibreOffice was not found. Install it to export PDFs.")
        return
    pages = pdf.pdf_pages(result)
    note = f" (expected {max_pages})" if max_pages and pages and pages > max_pages else ""
    print(f"PDF  {result} | pages: {pages}{note}")


def cmd_build(a: argparse.Namespace) -> None:
    spec = _load_spec(a.spec)
    _check(spec, "cv")
    out = _output_path(spec, a.spec)
    builder.build(spec, str(out))
    print(f"WROTE {out}")
    if EM_DASH in _texts(spec):
        print("WARNING: the spec contains an em dash")
    if a.pdf:
        _export_pdf(out)


def cmd_letter(a: argparse.Namespace) -> None:
    spec = _load_spec(a.spec)
    _check(spec, "letter")
    out = _output_path(spec, a.spec)
    letter.build(spec, str(out))
    print(f"WROTE {out}")
    if EM_DASH in _texts(spec):
        print("WARNING: the spec contains an em dash")
    if a.pdf:
        _export_pdf(out, max_pages=1)


def cmd_validate(a: argparse.Namespace) -> None:
    spec = _load_spec(a.spec)
    _check(spec, a.kind)
    print(f"{a.spec} is a valid {a.kind} spec.")


def _workspace(a: argparse.Namespace) -> learning.Workspace:
    root = a.workspace or os.environ.get("CVBUILDER_WORKSPACE") or "qa_workspace"
    try:
        return learning.Workspace.open(root)
    except FileNotFoundError as e:
        raise SystemExit(str(e)) from e


def cmd_qa(a: argparse.Namespace) -> None:
    if not a.cv and not a.letter:
        raise SystemExit("Give --cv and/or --letter.")
    ws = _workspace(a) if a.workspace else None
    if ws and not a.config:
        a.config = str(ws.config_path)
    res = qa.run_qa(
        cv=a.cv, letter=a.letter, original=a.original, notes=a.notes, config=a.config, measure_pages=not a.no_pdf
    )
    report = res.to_markdown()
    print(report)
    if ws:
        ws.record_qa(res, {"cv": a.cv, "letter": a.letter})
        print(f"Recorded in {ws.history_path}")
    if a.out:
        Path(a.out).write_text(report, encoding="utf-8")
    if a.strict and res.issues:
        raise SystemExit(1)


def cmd_ats(a: argparse.Namespace) -> None:
    cv_text = qa.any_text(a.cv)
    job_text = Path(a.job).read_text(encoding="utf-8")
    terms = None
    if a.terms:
        terms = [t.strip() for t in Path(a.terms).read_text(encoding="utf-8").splitlines() if t.strip()]
    result = ats.score(cv_text, job_text, terms)
    if a.json:
        print(
            json.dumps(
                {
                    "coverage": result.coverage,
                    "terms": result.terms,
                    "matched": result.matched,
                    "missing": result.missing,
                },
                indent=2,
            )
        )
    else:
        print(result.to_text())


def cmd_init(a: argparse.Namespace) -> None:
    ws = learning.Workspace.init(a.workspace or "qa_workspace")
    print(f"Workspace ready at {ws.root} with {len(ws.rules())} rules.")


def cmd_lesson_add(a: argparse.Namespace) -> None:
    ws = _workspace(a)
    proposed = None
    if a.propose_title:
        if not a.propose_text:
            raise SystemExit("--propose-text is required with --propose-title")
        try:
            auto = learning.parse_automation(a.auto)
        except ValueError as e:
            raise SystemExit(str(e)) from e
        proposed = {"title": a.propose_title, "text": a.propose_text, "category": a.category, "automation": auto}
    rec = ws.add_lesson(
        client=a.client,
        deliverable=a.deliverable,
        changed=a.changed,
        why=a.why,
        lesson=a.lesson,
        tags=(a.tags or "").split(","),
        proposed_rule=proposed,
        when=a.date,
    )
    print(f"Logged {rec['id']}" + (f" and proposed rule {rec['proposed_rule']}" if rec["proposed_rule"] else ""))


def cmd_lesson_list(a: argparse.Namespace) -> None:
    for x in _workspace(a).lessons():
        print(f"{x['id']}  {x['date']}  {x['deliverable']:<12} [{', '.join(x['tags'])}]  {x['lesson']}")


def cmd_rule_list(a: argparse.Namespace) -> None:
    for r in _workspace(a).rules():
        if a.status and r["status"] != a.status:
            continue
        auto = " [auto]" if r.get("automation") or r.get("check") else ""
        print(f"{r['id']:<7} {r['status']:<9} {r['title']}{auto}")


def cmd_rule_propose(a: argparse.Namespace) -> None:
    ws = _workspace(a)
    try:
        auto = learning.parse_automation(a.auto)
        evidence = [e.strip() for e in (a.evidence or "").split(",") if e.strip()]
        known = {x["id"] for x in ws.lessons()}
        unknown = [e for e in evidence if e not in known]
        if unknown:
            raise ValueError(f"Unknown lesson ID(s): {', '.join(unknown)}")
        rule = ws.propose_rule(a.title, a.text, a.category, auto, evidence)
    except ValueError as e:
        raise SystemExit(str(e)) from e
    print(f"Proposed {rule['id']}: {rule['title']}")


def cmd_rule_decide(a: argparse.Namespace) -> None:
    ws = _workspace(a)
    try:
        rec = ws.decide(a.rule_id, a.decision, a.reason, by=a.by)
    except (ValueError, KeyError) as e:
        raise SystemExit(str(e).strip("'")) from e
    rule = ws.rule(a.rule_id)
    extra = ""
    if rule.get("automation") and rec["decision"] in ("approved", "retired"):
        verb = "added to" if rec["decision"] == "approved" else "removed from"
        extra = f" Automatic check {verb} {ws.config_path.name}."
    print(f"{a.rule_id} {rec['decision']}.{extra}")


def cmd_review(a: argparse.Namespace) -> None:
    try:
        report = learning.monthly_review(_workspace(a), a.month)
    except ValueError as e:
        raise SystemExit(str(e)) from e
    print(report)
    if a.out:
        Path(a.out).write_text(report, encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="cvbuilder", description="Build house-style CVs and check their quality.")
    sub = ap.add_subparsers(dest="command", required=True)

    b = sub.add_parser("build", help="build a CV (.docx) from a JSON spec")
    b.add_argument("spec")
    b.add_argument("--pdf", action="store_true", help="also export a PDF")
    b.set_defaults(func=cmd_build)

    lt = sub.add_parser("letter", help="build a cover letter (.docx) from a JSON spec")
    lt.add_argument("spec")
    lt.add_argument("--pdf", action="store_true")
    lt.set_defaults(func=cmd_letter)

    v = sub.add_parser("validate", help="check a spec without building it")
    v.add_argument("spec")
    v.add_argument("--kind", choices=["cv", "letter"], default="cv")
    v.set_defaults(func=cmd_validate)

    q = sub.add_parser("qa", help="run quality checks on a built CV and/or letter")
    q.add_argument("--cv")
    q.add_argument("--letter")
    q.add_argument("--original", help="the source CV, for fidelity checks")
    q.add_argument("--notes", help="a notes file with an '## Unconfirmed' list")
    q.add_argument("--config", help="custom qa_config.json")
    q.add_argument("--out", help="write the report to this file")
    q.add_argument("--no-pdf", action="store_true", help="skip page counting")
    q.add_argument("--strict", action="store_true", help="exit with code 1 if any issue is found")
    q.add_argument("--workspace", help="use this workspace's rules and record the run in its QA history")
    q.set_defaults(func=cmd_qa)

    t = sub.add_parser("ats", help="score a CV's keyword coverage against a job ad")
    t.add_argument("--cv", required=True, help=".docx, .pdf or .txt")
    t.add_argument("--job", required=True, help="job ad as a .txt file")
    t.add_argument("--terms", help="optional file with one term per line, replacing automatic extraction")
    t.add_argument("--json", action="store_true", help="print JSON instead of text")
    t.set_defaults(func=cmd_ats)

    ws_help = "workspace folder (default: $CVBUILDER_WORKSPACE or ./qa_workspace)"

    i = sub.add_parser("init", help="create a learning-loop workspace")
    i.add_argument("--workspace", help=ws_help)
    i.set_defaults(func=cmd_init)

    les = sub.add_parser("lesson", help="log and list lessons").add_subparsers(dest="action", required=True)
    la = les.add_parser("add", help="log a lesson from an edit round")
    la.add_argument("--client", required=True, help="client name or a pseudonym")
    la.add_argument("--deliverable", required=True, choices=["CV", "Cover letter", "LinkedIn", "Other"])
    la.add_argument("--changed", required=True, help="what was changed")
    la.add_argument("--why", required=True, help="why it was changed")
    la.add_argument("--lesson", required=True, help="what to do differently from now on")
    la.add_argument("--tags", help="comma-separated tags, used to spot patterns")
    la.add_argument("--date", help="YYYY-MM-DD (default today)")
    la.add_argument("--propose-title", help="propose a rule from this lesson")
    la.add_argument("--propose-text")
    la.add_argument("--category", default="cv", choices=list(learning.CATEGORY_PREFIX))
    la.add_argument("--auto", help="automatic check, e.g. banned_phrase:going forward")
    la.add_argument("--workspace", help=ws_help)
    la.set_defaults(func=cmd_lesson_add)
    ll = les.add_parser("list", help="list lessons")
    ll.add_argument("--workspace", help=ws_help)
    ll.set_defaults(func=cmd_lesson_list)

    rul = sub.add_parser("rule", help="the rules register").add_subparsers(dest="action", required=True)
    rl = rul.add_parser("list", help="list rules")
    rl.add_argument("--status", choices=list(learning.STATUSES))
    rl.add_argument("--workspace", help=ws_help)
    rl.set_defaults(func=cmd_rule_list)
    rp = rul.add_parser("propose", help="propose a new rule")
    rp.add_argument("--title", required=True)
    rp.add_argument("--text", required=True)
    rp.add_argument("--category", required=True, choices=list(learning.CATEGORY_PREFIX))
    rp.add_argument("--auto", help="automatic check, e.g. banned_phrase:going forward")
    rp.add_argument("--evidence", help="comma-separated lesson IDs, e.g. LL-001,LL-004")
    rp.add_argument("--workspace", help=ws_help)
    rp.set_defaults(func=cmd_rule_propose)
    for decision in ("approve", "reject", "retire"):
        rd = rul.add_parser(decision, help=f"{decision} a rule (logged in the decision log)")
        rd.add_argument("rule_id")
        rd.add_argument("--reason", required=True)
        rd.add_argument("--by", default="owner", help="who made the decision")
        rd.add_argument("--workspace", help=ws_help)
        rd.set_defaults(func=cmd_rule_decide, decision=decision)

    rv = sub.add_parser("review", help="monthly review of lessons, QA history and pending rules (read-only)")
    rv.add_argument("--month", required=True, help="YYYY-MM")
    rv.add_argument("--out", help="also write the report to this file")
    rv.add_argument("--workspace", help=ws_help)
    rv.set_defaults(func=cmd_review)

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
