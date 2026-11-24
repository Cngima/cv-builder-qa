import zipfile

import pytest

from cvbuilder import builder, pdf, qa, schema


def test_example_specs_are_valid(cv_spec, letter_spec):
    assert schema.validate(cv_spec, schema.CV_SCHEMA) == []
    assert schema.validate(letter_spec, schema.LETTER_SCHEMA) == []


def test_missing_required_field_is_reported(cv_spec):
    del cv_spec["profile"]
    problems = schema.validate(cv_spec, schema.CV_SCHEMA)
    assert any("profile" in p for p in problems)


def test_unknown_section_type_is_reported(cv_spec):
    cv_spec["sections"].append({"heading": "X", "type": "table", "items": []})
    assert schema.validate(cv_spec, schema.CV_SCHEMA)


def test_experience_entry_needs_roles(cv_spec):
    cv_spec["sections"][0]["entries"][0].pop("roles")
    assert any("roles" in p for p in schema.validate(cv_spec, schema.CV_SCHEMA))


def test_cv_contains_every_section_in_order(built_cv):
    paras = qa.docx_paragraphs(str(built_cv))
    text = "\n".join(paras)
    order = [
        "AMINA WANJIRU",
        "PROFESSIONAL PROFILE",
        "CORE COMPETENCIES",
        "SKILLS SNAPSHOT",
        "PROFESSIONAL EXPERIENCE",
        "EDUCATION",
        "ADDITIONAL INFORMATION",
        "REFEREES",
    ]
    positions = [text.index(h) for h in order]
    assert positions == sorted(positions)
    assert "Key Achievements" in text


def test_cv_competencies_grid_has_three_columns(built_cv):
    xml = zipfile.ZipFile(built_cv).read("word/document.xml").decode()
    assert xml.count('<w:gridCol w:w="3249"/>') == 2
    assert 'w:fill="E8F5FB"' in xml


def test_linkedin_is_a_hyperlink(built_cv):
    rels = zipfile.ZipFile(built_cv).read("word/_rels/document.xml.rels").decode()
    assert "linkedin.com/in/example" in rels


def test_letter_has_subject_line(built_letter):
    text = "\n".join(qa.docx_paragraphs(str(built_letter)))
    assert "RE: APPLICATION FOR THE POSITION OF OPERATIONS COORDINATOR" in text
    assert text.strip().endswith("Amina Wanjiru")


def test_unknown_section_type_raises():
    with pytest.raises(ValueError):
        builder.section({"type": "table", "items": []})


@pytest.mark.skipif(not pdf.soffice_path(), reason="LibreOffice not installed")
def test_example_cv_is_two_pages_and_letter_one(built_cv, built_letter):
    assert pdf.page_count(str(built_cv)) == 2
    assert pdf.page_count(str(built_letter)) == 1
