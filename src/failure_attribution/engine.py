from __future__ import annotations

from .registry import RuleRegistry
from .rules import BUILTIN_RULES
from .schema import Report, Trace

LOCALIZED_CONFIDENCE = 0.7
SEMANTIC_CATEGORIES = frozenset(
    {"verification_hack", "requirement_misunderstanding", "incomplete_change"}
)


def attribute(trace: Trace, registry: RuleRegistry | None = None) -> Report:
    registry = registry or RuleRegistry(BUILTIN_RULES)
    findings = tuple(
        sorted(
            registry.run(trace),
            key=lambda finding: (finding.step, -finding.confidence),
        )
    )

    first_error = findings[0] if findings else None
    status = "not_attributed"
    if first_error is not None:
        same_step = [finding for finding in findings if finding.step == first_error.step]
        conflicting = len({finding.category for finding in same_step}) > 1
        if first_error.confidence >= LOCALIZED_CONFIDENCE and not conflicting:
            status = "localized"
        else:
            status = "candidate"

    return Report(
        trace_id=trace.trace_id,
        task_id=trace.task.task_id,
        outcome=trace.outcome,
        status=status,
        first_error=first_error,
        findings=findings,
        rules_run=tuple(rule.id for rule in registry.rules),
        requires_adjudication=first_error is not None
        and (status != "localized" or first_error.category in SEMANTIC_CATEGORIES),
    )
