import json

import pytest

from cvbuilder import cli


def test_build_writes_docx(tmp_path, cv_spec, capsys):
    cv_spec["output"] = str(tmp_path / "out.docx")
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(cv_spec), encoding="utf-8")
    cli.main(["build", str(spec)])
    assert (tmp_path / "out.docx").exists()
    assert "WROTE" in capsys.readouterr().out


def test_invalid_spec_exits_with_code_2(tmp_path, cv_spec, capsys):
    del cv_spec["name"]
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(cv_spec), encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        cli.main(["validate", str(spec)])
    assert e.value.code == 2
    assert "name" in capsys.readouterr().err


def test_qa_strict_fails_on_issues(tmp_path, cv_spec):
    cv_spec["profile"] += " Team player."
    cv_spec["output"] = str(tmp_path / "cv.docx")
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(cv_spec), encoding="utf-8")
    cli.main(["build", str(spec)])
    with pytest.raises(SystemExit) as e:
        cli.main(["qa", "--cv", str(tmp_path / "cv.docx"), "--no-pdf", "--strict"])
    assert e.value.code == 1


def test_ats_json_output(tmp_path, built_cv, job_text, capsys):
    job = tmp_path / "job.txt"
    job.write_text(job_text, encoding="utf-8")
    cli.main(["ats", "--cv", str(built_cv), "--job", str(job), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert 0 < data["coverage"] <= 100 and "Zapier" in data["matched"]
