from cvbuilder import ats


def test_extracts_lexicon_acronym_and_tool_terms(job_text):
    terms = ats.extract_terms(job_text)
    for t in ["Power BI", "Zapier", "KPI", "SQL", "ERP", "Odoo", "Make.com"]:
        assert any(x.lower() == t.lower() for x in terms), t


def test_part_of_longer_term_is_dropped(job_text):
    terms = ats.extract_terms(job_text)
    assert "BI" not in terms and "Power BI" in terms


def test_plural_and_singular_match():
    assert ats.contains("Built a dashboard for managers", "dashboards")
    assert ats.contains("Built dashboards for managers", "dashboard")


def test_hyphen_and_space_variants_match():
    assert ats.contains("Worked with cross functional teams", "cross-functional")


def test_whole_word_only():
    assert not ats.contains("Mastered SQLite", "SQL")
    assert not ats.contains("I make reports", "Make.com")


def test_score_counts_coverage():
    res = ats.score("Excel and Zapier daily", "", terms=["Excel", "Zapier", "SQL", "Power BI"])
    assert res.matched == ["Excel", "Zapier"]
    assert res.missing == ["SQL", "Power BI"]
    assert res.coverage == 50.0


def test_no_terms_means_zero_coverage():
    assert ats.score("anything", "", terms=[]).coverage == 0.0


def test_stoplist_acronyms_are_ignored():
    assert "EST" not in ats.extract_terms("Must work US hours (EST). Must know SQL.")
