import copy
import json
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.fixture
def cv_spec():
    return copy.deepcopy(json.loads((EXAMPLES / "amina_cv_spec.json").read_text(encoding="utf-8")))


@pytest.fixture
def letter_spec():
    return copy.deepcopy(json.loads((EXAMPLES / "amina_cover_letter_spec.json").read_text(encoding="utf-8")))


@pytest.fixture
def job_text():
    return (EXAMPLES / "job_ad_operations_coordinator.txt").read_text(encoding="utf-8")


@pytest.fixture
def built_cv(tmp_path, cv_spec):
    from cvbuilder import builder

    out = tmp_path / "cv.docx"
    builder.build(cv_spec, str(out))
    return out


@pytest.fixture
def built_letter(tmp_path, letter_spec):
    from cvbuilder import letter

    out = tmp_path / "letter.docx"
    letter.build(letter_spec, str(out))
    return out
