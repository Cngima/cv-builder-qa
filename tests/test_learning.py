import json

import pytest

from cvbuilder import cli, learning, qa
from cvbuilder.learning import Workspace


@pytest.fixture
def ws(tmp_path):
    return Workspace.init(tmp_path / "ws")


def test_init_seeds_approved_rules_and_config(ws):
    rules = ws.rules()
    assert {r["status"] for r in rules} == {"approved"}
    assert {"U-001", "CV-001", "CL-002"} <= {r["id"] for r in rules}
    assert ws.config_path.exists() and ws.lessons_path.exists()


def test_init_keeps_existing_files(ws):
    ws.add_lesson("A", "CV", "x", "y", "z")
    Workspace.init(ws.root)
    assert len(ws.lessons()) == 1


def test_lesson_ids_increment_and_tags_normalise(ws):
    a = ws.add_lesson("Client A", "CV", "c", "w", "l", tags=["Profile ", "profile", "Tone"])
    b = ws.add_lesson("Client B", "CV", "c", "w", "l")
    assert (a["id"], b["id"]) == ("LL-001", "LL-002")
    assert a["tags"] == ["profile", "tone"]


def test_lesson_can_propose_rule_with_evidence(ws):
    rec = ws.add_lesson(
        "Client A",
        "Cover letter",
        "c",
        "w",
        "l",
        proposed_rule={
            "title": "No 'going forward'",
            "text": "Cut filler.",
            "category": "letter",
            "automation": learning.parse_automation("banned_phrase:going forward"),
        },
    )
    rule = ws.rule(rec["proposed_rule"])
    assert rule["id"] == "CL-005" and rule["status"] == "proposed" and rule["evidence"] == ["LL-001"]


def test_rule_ids_are_per_category(ws):
    assert ws.propose_rule("t", "x", "linkedin")["id"] == "LI-001"
    assert ws.propose_rule("t", "x", "cv")["id"] == "CV-005"


def test_approve_adds_automatic_check_and_logs_decision(ws):
    rule = ws.propose_rule(
        "No 'going forward'", "Cut filler.", "universal", learning.parse_automation("banned_phrase:going forward")
    )
    ws.decide(rule["id"], "approve", "Removed in three letters", by="Carol")
    cfg = json.loads(ws.config_path.read_text())
    assert cfg["banned_phrases"]["going forward"].startswith(rule["id"] + ":")
    assert ws.decisions()[-1] == {
        "date": ws.decisions()[-1]["date"],
        "rule_id": rule["id"],
        "decision": "approved",
        "reason": "Removed in three letters",
        "by": "Carol",
    }


def test_approved_check_is_enforced_with_its_rule_id(ws, built_cv):
    rule = ws.propose_rule(
        "No 'calmly'", "Avoid soft adverbs.", "cv", learning.parse_automation("banned_phrase:calmly")
    )
    ws.decide(rule["id"], "approve", "test")
    res = qa.run_qa(cv=str(built_cv), config=str(ws.config_path), measure_pages=False)
    assert any(i.rule_id == rule["id"] for i in res.issues)


def test_retire_removes_automatic_check(ws):
    rule = ws.propose_rule("Allow WMS", "Common term.", "universal", learning.parse_automation("allowed_acronym:WMS"))
    ws.decide(rule["id"], "approve", "common")
    assert "WMS" in json.loads(ws.config_path.read_text())["acronyms_allowed_without_expansion"]
    ws.decide(rule["id"], "retire", "no longer needed")
    assert "WMS" not in json.loads(ws.config_path.read_text())["acronyms_allowed_without_expansion"]
    assert ws.rule(rule["id"])["status"] == "retired"


def test_rejected_rule_never_reaches_config(ws):
    rule = ws.propose_rule("x", "y", "cv", learning.parse_automation("banned_phrase:synergy"))
    ws.decide(rule["id"], "reject", "too strict")
    assert "synergy" not in json.loads(ws.config_path.read_text())["banned_phrases"]


@pytest.mark.parametrize("decision,status", [("approve", "approved"), ("retire", "proposed")])
def test_invalid_transitions_are_refused(ws, decision, status):
    rule_id = "U-001" if decision == "approve" else ws.propose_rule("x", "y", "cv")["id"]
    with pytest.raises(ValueError):
        ws.decide(rule_id, decision, "reason")


def test_decision_needs_reason(ws):
    rule = ws.propose_rule("x", "y", "cv")
    with pytest.raises(ValueError):
        ws.decide(rule["id"], "approve", "  ")


def test_bad_automation_is_refused():
    with pytest.raises(ValueError):
        learning.parse_automation("unknown:thing")
    with pytest.raises(ValueError):
        learning.parse_automation("personal_data_pattern:([")


def test_record_qa_keeps_rule_ids(ws, tmp_path, cv_spec):
    from cvbuilder import builder

    cv_spec["profile"] += " Team player."
    out = tmp_path / "cv.docx"
    builder.build(cv_spec, str(out))
    ws.record_qa(qa.run_qa(cv=str(out), measure_pages=False), {"cv": str(out)})
    assert ws.qa_history()[-1]["issues"][0]["rule_id"] == "U-002"


def _history(ws, month, issues_per_run):
    with ws.history_path.open("a") as f:
        for issues in issues_per_run:
            f.write(json.dumps({"date": f"{month}-10", "documents": {}, "issues": issues}) + "\n")


def test_review_finds_recurring_rules_acronyms_patterns_and_pending(ws):
    acr = {"document": "CV", "rule_id": "U-005", "check": "Acronym", "detail": "WMS is never spelled out"}
    rep = {"document": "CV", "rule_id": "CV-001", "check": "Profile repeats experience", "detail": "x"}
    _history(ws, "2026-11", [[acr, rep], [acr, rep], [rep]])
    ws.add_lesson("A", "CV", "c", "w", "Lead with outcomes", tags=["impact"], when="2026-10-20")
    ws.add_lesson("B", "CV", "c", "w", "Show the result first", tags=["impact"], when="2026-11-05")
    ws.propose_rule("Pending", "x", "cv")
    report = learning.monthly_review(ws, "2026-11", today="2026-12-20")
    assert "| CV-001 | The profile summarises, it does not repeat | 3 | 3 |" in report
    assert "allowed_acronym:WMS" in report
    assert "**impact** came up in 2 lessons (LL-001, LL-002)" in report
    assert "(overdue)" not in report or "Pending" in report
    assert "This review changes nothing" in report


def test_review_skips_patterns_already_covered_by_a_rule(ws):
    ws.add_lesson("A", "CV", "c", "w", "l1", tags=["impact"], when="2026-11-01")
    ws.add_lesson(
        "B",
        "CV",
        "c",
        "w",
        "l2",
        tags=["impact"],
        when="2026-11-02",
        proposed_rule={"title": "t", "text": "x", "category": "cv"},
    )
    report = learning.monthly_review(ws, "2026-11")
    assert "**impact**" not in report


def test_review_is_read_only(ws):
    before = {p.name: p.read_bytes() for p in ws.root.iterdir()}
    learning.monthly_review(ws, "2026-11")
    assert before == {p.name: p.read_bytes() for p in ws.root.iterdir()}


def test_review_rejects_bad_month(ws):
    with pytest.raises(ValueError):
        learning.monthly_review(ws, "Nov 2026")


def test_cli_end_to_end(tmp_path, built_cv, capsys):
    w = str(tmp_path / "ws")
    cli.main(["init", "--workspace", w])
    cli.main(
        [
            "lesson",
            "add",
            "--workspace",
            w,
            "--client",
            "Client A",
            "--deliverable",
            "CV",
            "--changed",
            "Removed 'calmly'",
            "--why",
            "Soft adverb",
            "--lesson",
            "Cut soft adverbs",
            "--tags",
            "tone",
            "--propose-title",
            "No 'calmly'",
            "--propose-text",
            "Cut soft adverbs",
            "--auto",
            "banned_phrase:calmly",
        ]
    )
    cli.main(["rule", "approve", "CV-005", "--reason", "Agreed", "--workspace", w])
    cli.main(["qa", "--cv", str(built_cv), "--no-pdf", "--workspace", w])
    out = capsys.readouterr().out
    assert "Logged LL-001 and proposed rule CV-005" in out
    assert "Automatic check added to qa_config.json" in out
    assert "| CV | CV-005 | Banned phrase |" in out
    assert len(Workspace.open(w).qa_history()) == 1


def test_cli_missing_workspace_explains(tmp_path):
    with pytest.raises(SystemExit) as e:
        cli.main(["rule", "list", "--workspace", str(tmp_path / "nope")])
    assert "cvbuilder init" in str(e.value)
