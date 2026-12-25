"""The JSON report's schema. Units are in the field names. Raise the version on any change."""

import jsonschema

SCHEMA_VERSION = "1.0.0"
NUMBER = {"type": ["number", "null"]}
AMOUNT = {"type": ["number", "null"], "minimum": 0}


def module(**fields) -> dict:
    """A module must have a status and reasons. If it is ok, it must also have its fields."""
    return {
        "type": "object",
        "required": ["status", "reasons"],
        "properties": {
            "status": {"enum": ["ok", "skipped", "failed"]},
            "reasons": {"type": "array", "items": {"type": "string"}},
            "detail": {"type": "string"},
            **fields,
        },
        "additionalProperties": False,
        "if": {"properties": {"status": {"const": "ok"}}},
        "then": {"required": list(fields)},
        "else": {"properties": {"reasons": {"minItems": 1}}},
    }


LESION = module(
    long_axis_mm=AMOUNT, short_axis_mm=AMOUNT, sop_instance_uid={"type": "string"}
)  # fmt: skip
LESION["properties"]["id"] = {"type": "string"}
LESION["required"] = ["id", *LESION["required"]]

SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "required": [
        "schema_version", "notice", "study_instance_uid", "series_instance_uid",
        "refused_series", "modules", "reason_texts", "model_versions",
    ],
    "properties": {
        "schema_version": {"const": SCHEMA_VERSION},
        "notice": {"const": "Research use only. Not for diagnosis."},
        "study_instance_uid": {"type": "string", "minLength": 1},
        "series_instance_uid": {"type": ["string", "null"]},
        "refused_series": {"type": "array"},
        "reason_texts": {"type": "object"},
        "model_versions": {"type": "object"},
        "modules": {
            "type": "object",
            "additionalProperties": False,
            "required": ["body_composition", "organs", "lesions"],
            "properties": {
                "body_composition": module(
                    l3_position_mm=NUMBER, muscle_area_cm2=AMOUNT, muscle_mean_hu=NUMBER,
                    subcutaneous_fat_area_cm2=AMOUNT, visceral_fat_area_cm2=AMOUNT,
                ),
                "organs": module(
                    liver_volume_ml=AMOUNT, liver_mean_hu=NUMBER, spleen_volume_ml=AMOUNT,
                    spleen_mean_hu=NUMBER, aorta_median_hu=NUMBER,
                    contrast={"enum": ["yes", "no", "unclear"]},
                    liver_fat_flag={"enum": ["below 40 HU", "not below 40 HU", "not assessed"]},
                    liver_fat_threshold_hu=NUMBER,
                ),
                "lesions": module(measurements={"type": "array", "items": LESION}),
            },
        },
    },
}  # fmt: skip


def validate(report: dict) -> None:
    jsonschema.validate(report, SCHEMA)
