"""Output schemas for X1 and X2, and strict parsing of model output against them."""

from __future__ import annotations

import json

import jsonschema

VALUE = {
    "type": "object",
    "additionalProperties": False,
    "required": ["status", "value", "unit", "period", "quote"],
    "properties": {
        # "found": the document states it; "not_stated": the model looked and it is absent (abstention)
        "status": {"enum": ["found", "not_stated"]},
        "value": {"type": ["number", "string", "null"]},
        "unit": {"type": ["string", "null"]},  # e.g. USD, USD_millions, percent, shares
        "period": {"type": ["string", "null"]},  # e.g. FY2025, Q3FY2026, FY2026_guidance
        "quote": {"type": ["string", "null"]},  # verbatim span supporting the value (source attribution)
    },
}


def x1_schema(field_ids: list[str]) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["fields"],
        "properties": {
            "fields": {
                "type": "object",
                "additionalProperties": False,
                "required": list(field_ids),
                "properties": {f: VALUE for f in field_ids},
            }
        },
    }


X2_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["severity", "category", "reason", "quote"],
    "properties": {
        "severity": {"enum": [0, 1, 2, 3]},  # 0 routine, 1 minor, 2 material, 3 critical
        "category": {"type": "string"},
        "reason": {"type": "string", "maxLength": 300},
        "quote": {"type": ["string", "null"]},
    },
}


class SchemaError(ValueError):
    pass


def parse(text: str, schema: dict) -> dict:
    """Parse JSON (allowing a fenced block) and validate. Raises SchemaError; the scorer counts
    such outputs as failures, never as abstentions."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        t = t.rsplit("```", 1)[0]
    try:
        obj = json.loads(t)
    except json.JSONDecodeError as exc:
        raise SchemaError(f"not JSON: {exc}") from exc
    try:
        jsonschema.validate(obj, schema)
    except jsonschema.ValidationError as exc:
        raise SchemaError(exc.message) from exc
    return obj
