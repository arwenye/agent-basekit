import pytest

from failure_attribution.registry import RuleRegistry
from failure_attribution.schema import Evidence, Finding


class _Rule:
    def __init__(self, rule_id):
        self.id = rule_id
        self.category = "process_violation"

    def check(self, trace):
        return [
            Finding(
                rule_id=self.id,
                category=self.category,
                step=1,
                summary="custom signal",
                evidence=(Evidence(1, "custom signal"),),
                confidence=0.9,
            )
        ]


def test_custom_rule_can_be_registered_and_run(make_trace):
    trace = make_trace([(1, "finish", {"claim": "done"})])
    registry = RuleRegistry([_Rule("custom")])

    findings = registry.run(trace)

    assert [finding.rule_id for finding in findings] == ["custom"]


def test_duplicate_rule_id_is_rejected():
    with pytest.raises(ValueError, match="duplicate rule id"):
        RuleRegistry([_Rule("same"), _Rule("same")])


def test_register_rejects_duplicates_after_construction():
    registry = RuleRegistry([_Rule("same")])

    with pytest.raises(ValueError, match="duplicate rule id"):
        registry.register(_Rule("same"))
