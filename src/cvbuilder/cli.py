"""Command line interface: cvbuilder build | letter | validate | qa | ats."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import ats, builder, letter, pdf, qa, schema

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


def cmd_qa(a: argparse.Namespace) -> None:
    if not a.cv and not a.letter:
        raise SystemExit("Give --cv and/or --letter.")
    res = qa.run_qa(
        cv=a.cv, letter=a.letter, original=a.original, notes=a.notes, config=a.config, measure_pages=not a.no_pdf
    )
    report = res.to_markdown()
    print(report)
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
    q.set_defaults(func=cmd_qa)

    t = sub.add_parser("ats", help="score a CV's keyword coverage against a job ad")
    t.add_argument("--cv", required=True, help=".docx, .pdf or .txt")
    t.add_argument("--job", required=True, help="job ad as a .txt file")
    t.add_argument("--terms", help="optional file with one term per line, replacing automatic extraction")
    t.add_argument("--json", action="store_true", help="print JSON instead of text")
    t.set_defaults(func=cmd_ats)

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
