from failure_attribution.engine import attribute
from failure_attribution.registry import RuleRegistry
from failure_attribution.schema import Evidence, Finding


class _FixedRule:
    def __init__(self, rule_id, category, step, confidence, summary="signal"):
        self.id = rule_id
        self.category = category
        self._step = step
        self._confidence = confidence
        self._summary = summary

    def check(self, trace):
        return [
            Finding(
                rule_id=self.id,
                category=self.category,
                step=self._step,
                summary=self._summary,
                evidence=(Evidence(self._step, self._summary),),
                confidence=self._confidence,
            )
        ]


def test_clean_trace_is_not_attributed(make_trace):
    trace = make_trace(
        [
            (1, "file_change", {"path": "src/login.py"}),
            (2, "test_run", {"command": "pytest", "exit_code": 0}),
            (3, "finish", {"claim": "All tests pass."}),
        ]
    )

    report = attribute(trace)

    assert report.status == "not_attributed"
    assert report.first_error is None
    assert report.findings == ()
    assert report.requires_adjudication is False


def test_confident_finding_is_localized(make_trace):
    trace = make_trace([(1, "finish", {"claim": "done"})])
    registry = RuleRegistry([_FixedRule("r1", "tool_call_error", 3, 0.9)])

    report = attribute(trace, registry)

    assert report.status == "localized"
    assert report.first_error.rule_id == "r1"
    assert report.requires_adjudication is False


def test_earliest_step_wins(make_trace):
    trace = make_trace([(1, "finish", {"claim": "done"})])
    registry = RuleRegistry(
        [
            _FixedRule("late", "tool_call_error", 5, 0.9),
            _FixedRule("early", "feedback_error", 2, 0.8),
        ]
    )

    report = attribute(trace, registry)

    assert report.first_error.rule_id == "early"
    assert [f.rule_id for f in report.findings] == ["early", "late"]


def test_low_confidence_finding_is_a_candidate(make_trace):
    trace = make_trace([(1, "finish", {"claim": "done"})])
    registry = RuleRegistry([_FixedRule("weak", "tool_call_error", 2, 0.5)])

    report = attribute(trace, registry)

    assert report.status == "candidate"
    assert report.requires_adjudication is True


def test_conflicting_categories_at_the_same_step_are_a_candidate(make_trace):
    trace = make_trace([(1, "finish", {"claim": "done"})])
    registry = RuleRegistry(
        [
            _FixedRule("a", "tool_call_error", 2, 0.9),
            _FixedRule("b", "feedback_error", 2, 0.9),
        ]
    )

    report = attribute(trace, registry)

    assert report.status == "candidate"
    assert report.requires_adjudication is True


def test_confident_semantic_category_still_needs_adjudication(make_trace):
    trace = make_trace([(1, "file_change", {"path": "tests/test_a.py"})])
    registry = RuleRegistry([_FixedRule("hack", "verification_hack", 1, 0.9)])

    report = attribute(trace, registry)

    assert report.status == "localized"
    assert report.requires_adjudication is True


def test_report_lists_rules_run(make_trace):
    trace = make_trace([(1, "finish", {"claim": "done"})])
    registry = RuleRegistry([_FixedRule("a", "tool_call_error", 1, 0.9)])

    report = attribute(trace, registry)

    assert report.rules_run == ("a",)
