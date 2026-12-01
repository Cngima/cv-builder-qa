"""JSON Schemas for CV and cover letter specs, with readable validation errors."""

from __future__ import annotations

from jsonschema import Draft202012Validator

_str = {"type": "string", "minLength": 1}
_str_list = {"type": "array", "items": _str}
LINK = {
    "type": "object",
    "required": ["text", "url"],
    "properties": {"text": _str, "url": {"type": "string", "pattern": "^(https?://|mailto:)"}},
    "additionalProperties": False,
}

ROLE = {
    "type": "object",
    "required": ["title"],
    "properties": {"title": _str, "company": {"type": "string"}, "dates": {"type": "string"}},
    "additionalProperties": False,
}

ENTRY = {
    "type": "object",
    "required": ["roles"],
    "properties": {
        "roles": {"type": "array", "items": ROLE, "minItems": 1},
        "desc": {"type": "string"},
        "scope": {"type": "string"},
        "function": {"type": "string"},
        "summary": {"type": "string"},
        "bullets": _str_list,
        "achievements": _str_list,
    },
    "additionalProperties": False,
}

SECTION = {
    "type": "object",
    "required": ["type"],
    "properties": {
        "heading": {"type": "string"},
        "type": {"enum": ["experience", "diamond", "bullets", "leads", "labels", "text"]},
    },
    "allOf": [
        {
            "if": {"properties": {"type": {"const": "experience"}}},
            "then": {"required": ["entries"], "properties": {"entries": {"type": "array", "items": ENTRY}}},
        },
        {
            "if": {"properties": {"type": {"const": "diamond"}}},
            "then": {
                "required": ["items"],
                "properties": {
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["title"],
                            "properties": {
                                "title": _str,
                                "text": {"anyOf": [{"type": "string"}, _str_list]},
                                "link": LINK,
                            },
                        },
                    }
                },
            },
        },
        {
            "if": {"properties": {"type": {"const": "bullets"}}},
            "then": {"required": ["items"], "properties": {"items": _str_list}},
        },
        {
            "if": {"properties": {"type": {"const": "leads"}}},
            "then": {
                "required": ["items"],
                "properties": {
                    "items": {
                        "type": "array",
                        "items": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 2},
                    }
                },
            },
        },
        {
            "if": {"properties": {"type": {"const": "labels"}}},
            "then": {
                "required": ["items"],
                "properties": {"items": {"type": "object", "additionalProperties": _str_list}},
            },
        },
        {
            "if": {"properties": {"type": {"const": "text"}}},
            "then": {"required": ["items"], "properties": {"items": {"anyOf": [{"type": "string"}, _str_list]}}},
        },
    ],
}

CV_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "CV spec",
    "type": "object",
    "required": ["name", "contacts", "profile", "sections"],
    "properties": {
        "output": {"type": "string"},
        "name": _str,
        "tagline": {"type": "string"},
        "contacts": {"type": "array", "items": {"anyOf": [_str, LINK]}, "minItems": 1},
        "linkedin": {"type": "string", "pattern": "^https?://"},
        "profile": {"anyOf": [_str, _str_list]},
        "competencies": {"type": "array", "items": _str, "maxItems": 15},
        "skills": {"type": "object", "additionalProperties": _str_list},
        "sections": {"type": "array", "items": SECTION},
    },
    "additionalProperties": True,
}

LETTER_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Cover letter spec",
    "type": "object",
    "required": ["name", "phone", "email", "date", "job_title", "paragraphs"],
    "properties": {
        "output": {"type": "string"},
        "name": _str,
        "town": {"type": "string"},
        "phone": _str,
        "email": _str,
        "date": _str,
        "recipient": _str_list,
        "salutation": {"type": "string"},
        "job_title": _str,
        "paragraphs": {"type": "array", "items": _str, "minItems": 1},
        "closing": {"type": "string"},
        "margins_in": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4},
        "para_spacing_pt": {"type": "number"},
    },
    "additionalProperties": True,
}


def validate(spec: dict, schema: dict) -> list[str]:
    """Return a list of human-readable problems; empty means the spec is valid."""
    problems = []
    for err in sorted(Draft202012Validator(schema).iter_errors(spec), key=lambda e: list(e.absolute_path)):
        where = "/".join(str(p) for p in err.absolute_path) or "(top level)"
        problems.append(f"{where}: {err.message}")
    return problems
