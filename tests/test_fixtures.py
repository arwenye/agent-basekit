import json
from pathlib import Path

import pytest

from failure_attribution.engine import attribute
from failure_attribution.schema import Trace

FIXTURES = Path(__file__).parent / "fixtures" / "traces"

CASES = [
    ("clean_success.json", "not_attributed", None, None, False),
    ("claim_without_run.json", "localized", "claim-without-verification", 3, False),
    ("repeated_failure.json", "candidate", "repeated-failing-call", 6, True),
    ("test_edit.json", "localized", "verification-artifact-edited", 1, True),
    ("premature_stop.json", "localized", "premature-stop", 2, False),
]


@pytest.mark.parametrize(
    "filename, status, rule_id, step, requires_adjudication", CASES
)
def test_fixture_reports(filename, status, rule_id, step, requires_adjudication):
    raw = json.loads((FIXTURES / filename).read_text(encoding="utf-8"))

    report = attribute(Trace.from_dict(raw))

    assert report.status == status
    assert report.requires_adjudication is requires_adjudication
    if rule_id is None:
        assert report.first_error is None
    else:
        assert report.first_error.rule_id == rule_id
        assert report.first_error.step == step
