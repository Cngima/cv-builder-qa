from cvbuilder import builder, qa


def checks(res):
    return [i.check for i in res.issues]


def build(tmp_path, spec, name="cv.docx"):
    out = tmp_path / name
    builder.build(spec, str(out))
    return str(out)


def test_clean_example_passes(built_cv, built_letter):
    res = qa.run_qa(cv=str(built_cv), letter=str(built_letter), measure_pages=False)
    assert res.issues == []


def test_em_dash_is_flagged(tmp_path, cv_spec):
    cv_spec["profile"] += " Reliable " + chr(0x2014) + " always."
    assert "Em dash" in checks(qa.run_qa(cv=build(tmp_path, cv_spec), measure_pages=False))


def test_banned_phrase_is_flagged(tmp_path, cv_spec):
    cv_spec["profile"] = "A results-driven coordinator. " + cv_spec["profile"]
    assert "Banned phrase" in checks(qa.run_qa(cv=build(tmp_path, cv_spec), measure_pages=False))


def test_personal_data_is_flagged(tmp_path, cv_spec):
    cv_spec["sections"][-2]["items"].append(["Date of Birth", "1 January 1990"])
    assert "Personal data" in checks(qa.run_qa(cv=build(tmp_path, cv_spec), measure_pages=False))


def test_unexplained_acronym_is_flagged(tmp_path, cv_spec):
    cv_spec["profile"] += " Experienced with WMS tools."
    res = qa.run_qa(cv=build(tmp_path, cv_spec), measure_pages=False)
    assert any(i.check == "Acronym" and "WMS" in i.detail for i in res.issues)


def test_acronym_used_before_expansion_is_flagged(tmp_path, cv_spec):
    cv_spec["profile"] += " Tracks OTIF daily. Measures On Time In Full (OTIF)."
    res = qa.run_qa(cv=build(tmp_path, cv_spec), measure_pages=False)
    assert any("OTIF is used before it is spelled out" in i.detail for i in res.issues)


def test_profile_repeating_experience_is_flagged(tmp_path, cv_spec):
    bullet = cv_spec["sections"][0]["entries"][0]["bullets"][0]
    cv_spec["profile"] += " " + bullet
    assert "Profile repeats experience" in checks(qa.run_qa(cv=build(tmp_path, cv_spec), measure_pages=False))


def test_letter_copying_cv_is_flagged(tmp_path, cv_spec, letter_spec):
    from cvbuilder import letter

    letter_spec["paragraphs"][1] = cv_spec["sections"][0]["entries"][0]["bullets"][1]
    out = tmp_path / "letter.docx"
    letter.build(letter_spec, str(out))
    res = qa.run_qa(cv=build(tmp_path, cv_spec), letter=str(out), measure_pages=False)
    assert "Copies the CV word for word" in checks(res)


def test_fidelity_reports_missing_figures(tmp_path, built_cv):
    original = tmp_path / "original.txt"
    original.write_text("Managed 25 riders and cut costs by 18% in 2021.", encoding="utf-8")
    res = qa.run_qa(cv=str(built_cv), original=str(original), measure_pages=False)
    detail = next(i.detail for i in res.issues if i.check == "Fidelity")
    assert "25" in detail and "18%" in detail and "2021" in detail


def test_unconfirmed_fact_is_flagged(tmp_path, built_cv):
    notes = tmp_path / "notes.md"
    notes.write_text("## Unconfirmed\n- Raised on-time delivery to 94% | asked 1 Nov\n\n## Other\n", encoding="utf-8")
    res = qa.run_qa(cv=str(built_cv), notes=str(notes), measure_pages=False)
    assert "Unconfirmed fact still in document" in checks(res)


def test_custom_config_is_used(tmp_path, built_cv):
    import json

    cfg = qa.load_config()
    cfg["banned_phrases"]["calmly"] = "test rule"
    path = tmp_path / "cfg.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    res = qa.run_qa(cv=str(built_cv), config=str(path), measure_pages=False)
    assert any("calmly" in i.detail for i in res.issues)


def test_report_markdown_lists_issues(tmp_path, cv_spec):
    cv_spec["profile"] += " Team player."
    md = qa.run_qa(cv=build(tmp_path, cv_spec), measure_pages=False).to_markdown()
    assert "| CV | U-002 | Banned phrase |" in md


def test_issues_carry_rule_ids(tmp_path, cv_spec):
    cv_spec["profile"] += " Reliable " + chr(0x2014) + " always. Uses WMS daily."
    res = qa.run_qa(cv=build(tmp_path, cv_spec), measure_pages=False)
    ids = {i.check: i.rule_id for i in res.issues}
    assert ids["Em dash"] == "U-001" and ids["Acronym"] == "U-005"


def test_marital_status_only_matches_a_status_not_ordinary_words():
    import json
    import re
    from importlib import resources

    cfg = json.loads((resources.files("cvbuilder") / "data" / "qa_config.json").read_text(encoding="utf-8"))
    pat = next(p for p, why in cfg["personal_data_patterns"].items() if "marital" in why)
    for text in ["Marital Status: Single", "Single", "Married, two children"]:
        assert re.search(pat, text, re.I), text
    for text in ["Built a single-source-of-truth tracker.", "Gave managers a single view of risk."]:
        assert not re.search(pat, text, re.I), text


def test_letter_subject_line_is_not_read_as_acronyms(built_letter):
    res = qa.run_qa(letter=str(built_letter), measure_pages=False)
    flagged = {i.detail.split()[0] for i in res.issues if i.check == "Acronym"}
    assert not flagged & {"FOR", "THE", "POSITION", "OF", "APPLICATION"}
