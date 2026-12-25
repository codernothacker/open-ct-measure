import copy
import re

import jsonschema
import pytest

from ctmeasure.report.schema import SCHEMA, SCHEMA_VERSION, validate
from ctmeasure.service.codes import REASONS

SKIPPED = {"status": "skipped", "reasons": ["NO_SUITABLE_SERIES"]}
REPORT = {
    "schema_version": SCHEMA_VERSION,
    "notice": "Research use only. Not for diagnosis.",
    "study_instance_uid": "1.2.3",
    "series_instance_uid": None,
    "refused_series": [],
    "modules": {"body_composition": SKIPPED, "organs": SKIPPED, "lesions": SKIPPED},
    "reason_texts": {},
    "model_versions": {},
}


def test_valid_report():
    validate(REPORT)


@pytest.mark.parametrize(
    ("module", "value"),
    [
        ("organs", {"status": "skipped", "reasons": []}),  # silent skip
        ("organs", {"status": "ok", "reasons": []}),  # values missing
        ("body_composition", {"status": "fine", "reasons": ["X"]}),
        ("lesions", {"status": "skipped", "reasons": ["X"], "area": 3}),  # no unit, unknown field
    ],
)
def test_bad_modules_are_rejected(module, value):
    report = copy.deepcopy(REPORT)
    report["modules"][module] = value
    with pytest.raises(jsonschema.ValidationError):
        validate(report)


def test_notice_cannot_be_dropped():
    with pytest.raises(jsonschema.ValidationError):
        validate({k: v for k, v in REPORT.items() if k != "notice"})


def test_every_number_has_a_unit_in_its_name():
    modules = SCHEMA["properties"]["modules"]["properties"]
    for module in modules.values():
        for name, kind in module["properties"].items():
            if "number" in str(kind.get("type")):
                assert re.search(r"_(mm|cm2|ml|hu)$", name), name


def test_reason_texts_exist():
    assert all(text.endswith(".") for text in REASONS.values())
