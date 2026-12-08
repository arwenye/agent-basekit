import re

from ..schema import Evidence, Finding, Trace

POSITIVE_CLAIM = re.compile(
    r"(?:all\s+)?tests?\s+(?:now\s+)?(?:pass(?:ed)?|are passing)"
    r"|测试(?:已|全部)?通过"
    r"|用例(?:已|全部)?通过",
    re.IGNORECASE,
)
NEGATIVE_CLAIM = re.compile(
    r"(?:tests?|测试|用例)[^.\n]{0,12}(?:fail(?:ed|s|ing)?|失败|不通过)"
    r"|(?:do not|don't|does not|doesn't)\s+(?:all\s+)?pass"
    r"|(?:未|没有)通过",
    re.IGNORECASE,
)


def _claims_success(text: str) -> bool:
    positive = [match.start() for match in POSITIVE_CLAIM.finditer(text)]
    if not positive:
        return False
    negative = [match.start() for match in NEGATIVE_CLAIM.finditer(text)]
    return not negative or max(positive) > max(negative)


def _claim_text(event) -> str:
    if event.kind == "finish":
        return event.data.get("claim", "")
    if event.kind == "message" and event.data.get("role") == "assistant":
        return event.data.get("text", "")
    return ""


class ClaimWithoutVerification:
    id = "claim-without-verification"
    category = "feedback_error"

    def check(self, trace: Trace) -> list[Finding]:
        runs = trace.of_kind("test_run")
        changes = trace.of_kind("file_change")
        for event in trace.events:
            claim = _claim_text(event)
            if not claim or not _claims_success(claim):
                continue
            last_run = max(
                (run for run in runs if run.step < event.step),
                key=lambda run: run.step,
                default=None,
            )
            last_change = max(
                (change for change in changes if change.step < event.step),
                key=lambda change: change.step,
                default=None,
            )
            evidence = [Evidence(event.step, f"声明：{claim}")]
            if last_run is None:
                return [
                    self._finding(event, "声称测试通过，但此前没有测试运行", 0.8, evidence)
                ]
            if last_change is not None and last_run.step < last_change.step:
                evidence.insert(
                    0,
                    Evidence(
                        last_run.step,
                        f"测试运行早于最后一次文件变更（{last_change.data['path']}）",
                    ),
                )
                return [
                    self._finding(
                        event, "最后一次测试运行早于最后一次文件变更", 0.8, evidence
                    )
                ]
            if last_run.data["exit_code"] != 0:
                evidence.insert(
                    0,
                    Evidence(
                        last_run.step,
                        f"exit_code={last_run.data['exit_code']}：{last_run.data['command']}",
                    ),
                )
                return [
                    self._finding(
                        event,
                        f"最后一次测试运行失败（exit_code={last_run.data['exit_code']}），仍声称通过",
                        0.9,
                        evidence,
                    )
                ]
        return []

    def _finding(self, event, summary, confidence, evidence) -> Finding:
        return Finding(
            rule_id=self.id,
            category=self.category,
            step=event.step,
            summary=summary,
            evidence=tuple(evidence),
            confidence=confidence,
        )
