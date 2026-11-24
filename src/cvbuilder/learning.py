"""The learning loop: lessons become proposed rules, approved rules become automatic checks.

A workspace is a folder of plain JSON files that a person can read, edit and version:

    rules.json          the rules register: every house rule, its status and the lessons behind it
    lessons.jsonl       one lesson per edit round: what was changed, why, and what was learned
    decisions.jsonl     every approve / reject / retire decision, with the date, who decided and why
    qa_history.jsonl    every QA run recorded with --workspace, issue by issue, with its rule ID
    qa_config.json      the workspace's own copy of the automatic checks (edited only by rule approval)

The flow:

    edit round -> lesson (with an optional proposed rule) -> monthly review spots patterns
    -> a person approves or rejects -> an approved rule that can be checked automatically
    is written into qa_config.json -> the QA checker enforces it from the next run

Nothing here changes a rule without an explicit human decision, and the review is read-only.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from importlib import resources
from pathlib import Path

from .qa import QAResult

CATEGORY_PREFIX = {"universal": "U", "cv": "CV", "letter": "CL", "linkedin": "LI"}
AUTOMATION_TYPES = {
    "banned_phrase": "banned_phrases",
    "personal_data_pattern": "personal_data_patterns",
    "allowed_acronym": "acronyms_allowed_without_expansion",
}
STATUSES = ("proposed", "approved", "rejected", "retired")
STALE_DAYS = 30


def _today() -> str:
    return date.today().isoformat()


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _append_jsonl(path: Path, record: dict) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def parse_automation(spec: str | None) -> dict | None:
    """Parse 'banned_phrase:going forward' into {'type': 'banned_phrase', 'value': 'going forward'}."""
    if not spec:
        return None
    kind, sep, value = spec.partition(":")
    kind, value = kind.strip(), value.strip()
    if not sep or kind not in AUTOMATION_TYPES or not value:
        raise ValueError(f"Automation must look like '<type>:<value>' with type one of: {', '.join(AUTOMATION_TYPES)}")
    if kind == "personal_data_pattern":
        try:
            re.compile(value)
        except re.error as e:
            raise ValueError(f"Not a valid regular expression: {e}") from e
    return {"type": kind, "value": value}


@dataclass
class Workspace:
    root: Path

    @property
    def rules_path(self) -> Path:
        return self.root / "rules.json"

    @property
    def lessons_path(self) -> Path:
        return self.root / "lessons.jsonl"

    @property
    def decisions_path(self) -> Path:
        return self.root / "decisions.jsonl"

    @property
    def history_path(self) -> Path:
        return self.root / "qa_history.jsonl"

    @property
    def config_path(self) -> Path:
        return self.root / "qa_config.json"

    # ---------- set up ----------
    @classmethod
    def init(cls, root: str | Path) -> Workspace:
        """Create a workspace seeded with the built-in rules and checks. Existing files are kept."""
        ws = cls(Path(root))
        ws.root.mkdir(parents=True, exist_ok=True)
        if not ws.rules_path.exists():
            seed = json.loads((resources.files("cvbuilder") / "data" / "rules_seed.json").read_text(encoding="utf-8"))
            for r in seed:
                r.update(status="approved", evidence=[], created=_today(), decided=_today(), automation=None)
            _write_json(ws.rules_path, seed)
        if not ws.config_path.exists():
            ws.config_path.write_text(
                (resources.files("cvbuilder") / "data" / "qa_config.json").read_text(encoding="utf-8"), encoding="utf-8"
            )
        for p in (ws.lessons_path, ws.decisions_path, ws.history_path):
            p.touch(exist_ok=True)
        return ws

    @classmethod
    def open(cls, root: str | Path) -> Workspace:
        ws = cls(Path(root))
        if not ws.rules_path.exists():
            raise FileNotFoundError(f"No workspace at {ws.root}. Run: cvbuilder init --workspace {ws.root}")
        return ws

    # ---------- reading ----------
    def rules(self) -> list[dict]:
        return json.loads(self.rules_path.read_text(encoding="utf-8"))

    def rule(self, rule_id: str) -> dict:
        for r in self.rules():
            if r["id"] == rule_id:
                return r
        raise KeyError(f"No rule {rule_id}")

    def lessons(self) -> list[dict]:
        return _read_jsonl(self.lessons_path)

    def decisions(self) -> list[dict]:
        return _read_jsonl(self.decisions_path)

    def qa_history(self) -> list[dict]:
        return _read_jsonl(self.history_path)

    # ---------- writing ----------
    def _next_rule_id(self, category: str) -> str:
        prefix = CATEGORY_PREFIX[category]
        nums = [int(r["id"].split("-")[1]) for r in self.rules() if r["id"].startswith(prefix + "-")]
        return f"{prefix}-{max(nums, default=0) + 1:03d}"

    def propose_rule(
        self,
        title: str,
        text: str,
        category: str,
        automation: dict | None = None,
        evidence: list[str] | None = None,
        created: str | None = None,
    ) -> dict:
        if category not in CATEGORY_PREFIX:
            raise ValueError(f"Category must be one of: {', '.join(CATEGORY_PREFIX)}")
        rules = self.rules()
        rule = {
            "id": self._next_rule_id(category),
            "category": category,
            "title": title,
            "text": text,
            "status": "proposed",
            "evidence": evidence or [],
            "automation": automation,
            "check": "Banned phrase"
            if automation and automation["type"] == "banned_phrase"
            else ("Personal data" if automation and automation["type"] == "personal_data_pattern" else None),
            "created": created or _today(),
            "decided": None,
        }
        rules.append(rule)
        _write_json(self.rules_path, rules)
        return rule

    def add_lesson(
        self,
        client: str,
        deliverable: str,
        changed: str,
        why: str,
        lesson: str,
        tags: list[str] | None = None,
        proposed_rule: dict | None = None,
        when: str | None = None,
    ) -> dict:
        """Record a lesson; if it carries a proposed rule, add that rule as 'proposed' with this lesson as evidence."""
        lessons = self.lessons()
        lesson_id = f"LL-{len(lessons) + 1:03d}"
        record = {
            "id": lesson_id,
            "date": when or _today(),
            "client": client,
            "deliverable": deliverable,
            "changed": changed,
            "why": why,
            "lesson": lesson,
            "tags": sorted({t.strip().lower() for t in (tags or []) if t.strip()}),
            "proposed_rule": None,
        }
        if proposed_rule:
            rule = self.propose_rule(evidence=[lesson_id], created=record["date"], **proposed_rule)
            record["proposed_rule"] = rule["id"]
        _append_jsonl(self.lessons_path, record)
        return record

    def link_evidence(self, rule_id: str, lesson_id: str) -> None:
        rules = self.rules()
        for r in rules:
            if r["id"] == rule_id and lesson_id not in r["evidence"]:
                r["evidence"].append(lesson_id)
        _write_json(self.rules_path, rules)

    def decide(self, rule_id: str, decision: str, reason: str, by: str = "owner") -> dict:
        """Approve, reject or retire a rule, log the decision, and update the automatic checks to match."""
        allowed = {"approve": "approved", "reject": "rejected", "retire": "retired"}
        if decision not in allowed:
            raise ValueError("Decision must be approve, reject or retire")
        if not reason.strip():
            raise ValueError("Every decision needs a reason")
        rules = self.rules()
        rule = next((r for r in rules if r["id"] == rule_id), None)
        if rule is None:
            raise KeyError(f"No rule {rule_id}")
        new_status = allowed[decision]
        if decision in ("approve", "reject") and rule["status"] != "proposed":
            raise ValueError(f"{rule_id} is {rule['status']}; only proposed rules can be approved or rejected")
        if decision == "retire" and rule["status"] != "approved":
            raise ValueError(f"{rule_id} is {rule['status']}; only approved rules can be retired")
        rule["status"], rule["decided"] = new_status, _today()
        _write_json(self.rules_path, rules)
        if rule.get("automation"):
            if new_status == "approved":
                self._apply_automation(rule)
            elif new_status == "retired":
                self._remove_automation(rule)
        record = {"date": _today(), "rule_id": rule_id, "decision": new_status, "reason": reason, "by": by}
        _append_jsonl(self.decisions_path, record)
        return record

    def _apply_automation(self, rule: dict) -> None:
        cfg = json.loads(self.config_path.read_text(encoding="utf-8"))
        a = rule["automation"]
        key = AUTOMATION_TYPES[a["type"]]
        if a["type"] == "allowed_acronym":
            if a["value"] not in cfg[key]:
                cfg[key].append(a["value"])
        else:
            cfg[key][a["value"]] = f"{rule['id']}: {rule['title']}"
        _write_json(self.config_path, cfg)

    def _remove_automation(self, rule: dict) -> None:
        cfg = json.loads(self.config_path.read_text(encoding="utf-8"))
        a = rule["automation"]
        key = AUTOMATION_TYPES[a["type"]]
        if a["type"] == "allowed_acronym":
            cfg[key] = [x for x in cfg[key] if x != a["value"]]
        else:
            cfg[key].pop(a["value"], None)
        _write_json(self.config_path, cfg)

    def record_qa(self, result: QAResult, documents: dict[str, str | None]) -> dict:
        """Append one QA run to the history so the monthly review can find repeated problems."""
        record = {
            "date": _today(),
            "documents": {k: Path(v).name for k, v in documents.items() if v},
            "issues": [
                {"document": i.document, "rule_id": i.rule_id, "check": i.check, "detail": i.detail}
                for i in result.issues
            ],
        }
        _append_jsonl(self.history_path, record)
        return record


# ---------- the monthly review ----------
def monthly_review(ws: Workspace, month: str, today: str | None = None) -> str:
    """A read-only report for one month (YYYY-MM): what was learned, what keeps going wrong,
    and which rules are waiting for a decision. It drafts proposals; it never changes a rule."""
    if not re.fullmatch(r"\d{4}-\d{2}", month):
        raise ValueError("Month must look like 2026-11")
    today = today or _today()
    rules = {r["id"]: r for r in ws.rules()}
    lessons = ws.lessons()
    month_lessons = [x for x in lessons if x["date"].startswith(month)]
    runs = [x for x in ws.qa_history() if x["date"].startswith(month)]
    decisions = [x for x in ws.decisions() if x["date"].startswith(month)]

    out = [f"# Monthly rules review: {month}", ""]
    out.append(
        f"{len(month_lessons)} lesson(s) logged, {len(runs)} QA run(s) recorded, "
        f"{len(decisions)} decision(s) made this month."
    )

    # 1. Rules that keep being broken
    per_rule_docs: dict[str, set] = defaultdict(set)
    per_rule_count: Counter = Counter()
    for run_i, run in enumerate(runs):
        for issue in run["issues"]:
            key = issue["rule_id"] or f"(no rule) {issue['check']}"
            per_rule_count[key] += 1
            per_rule_docs[key].add(run_i)
    recurring = [(k, per_rule_count[k], len(per_rule_docs[k])) for k in per_rule_count if len(per_rule_docs[k]) >= 2]
    out += ["", "## Rules broken in two or more QA runs", ""]
    if recurring:
        out += ["| Rule | Title | Issues | Runs |", "|---|---|---|---|"]
        for k, n, d in sorted(recurring, key=lambda x: (-x[2], -x[1])):
            out.append(f"| {k} | {rules.get(k, {}).get('title', '')} | {n} | {d} |")
        out.append("")
        out.append("A rule broken again and again needs a better drafting habit or template, not only a check.")
    else:
        out.append("None.")

    # 2. Unexplained acronyms that keep appearing: candidates for the allowed list
    acr_runs: dict[str, set] = defaultdict(set)
    for run_i, run in enumerate(runs):
        for issue in run["issues"]:
            if issue["check"] == "Acronym":
                acr = issue["detail"].split()[0]
                acr_runs[acr].add(run_i)
    common_acr = sorted(a for a, r in acr_runs.items() if len(r) >= 2)
    out += ["", "## Acronyms flagged in two or more runs", ""]
    if common_acr:
        out.append("If these are widely understood in your market, propose adding them to the allowed list:")
        out.append("")
        for a in common_acr:
            out.append(
                f'- {a}: `cvbuilder rule propose --category universal --title "Allow {a} without expansion" '
                f'--text "{a} is widely understood" --auto allowed_acronym:{a}`'
            )
    else:
        out.append("None.")

    # 3. Lesson patterns not yet covered by a rule
    covered = {e for r in rules.values() if r["status"] in ("approved", "proposed") for e in r["evidence"]}
    tag_lessons: dict[str, list] = defaultdict(list)
    for x in lessons:
        if x["id"] in covered:
            continue
        for t in x["tags"]:
            tag_lessons[t].append(x)
    patterns = {t: xs for t, xs in tag_lessons.items() if len(xs) >= 2 and any(x in month_lessons for x in xs)}
    out += ["", "## Patterns in lessons with no rule yet", ""]
    if patterns:
        for t, xs in sorted(patterns.items(), key=lambda kv: -len(kv[1])):
            ids = ",".join(x["id"] for x in xs)
            out.append(
                f"- **{t}** came up in {len(xs)} lessons ({ids.replace(',', ', ')}). Latest lesson: {xs[-1]['lesson']}"
            )
            out.append(
                f'  Draft: `cvbuilder rule propose --category <cv|letter|linkedin|universal> --title "..." '
                f'--text "..." --evidence {ids}`'
            )
    else:
        out.append("None.")

    # 4. Rules waiting for a decision
    pending = [r for r in rules.values() if r["status"] == "proposed"]
    out += ["", "## Proposed rules waiting for a decision", ""]
    if pending:
        out += ["| Rule | Title | Evidence | Proposed | Automatic check | Waiting |", "|---|---|---|---|---|---|"]
        for r in pending:
            days = (date.fromisoformat(today) - date.fromisoformat(r["created"])).days
            stale = f"{days} days" + (" (overdue)" if days > STALE_DAYS else "")
            auto = f"{r['automation']['type']}: {r['automation']['value']}" if r.get("automation") else "no"
            out.append(
                f"| {r['id']} | {r['title']} | {', '.join(r['evidence']) or 'none'} | {r['created']} | "
                f"{auto} | {stale} |"
            )
        out += [
            "",
            'Decide with `cvbuilder rule approve <ID> --reason "..."` or `cvbuilder rule reject <ID> --reason "..."`.',
        ]
    else:
        out.append("None.")

    # 5. This month's decisions and lessons, for the record
    out += ["", "## Decisions this month", ""]
    out += [f"- {d['date']}: {d['rule_id']} {d['decision']} by {d['by']} ({d['reason']})" for d in decisions] or [
        "None."
    ]
    out += ["", "## Lessons this month", ""]
    out += [f"- {x['id']} ({x['date']}, {x['deliverable']}): {x['lesson']}" for x in month_lessons] or ["None."]
    out += ["", "This review changes nothing. Every rule change needs an explicit decision."]
    return "\n".join(out) + "\n"
