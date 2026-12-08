import json

from ..schema import Event, Evidence, Finding, Trace

REPEAT_THRESHOLD = 3


class RepeatedFailingCall:
    id = "repeated-failing-call"
    category = "tool_call_error"

    def check(self, trace: Trace) -> list[Finding]:
        calls = {event.data["call_id"]: event for event in trace.of_kind("tool_call")}
        failures: dict[tuple[str, str], list[Event]] = {}

        for event in trace.events:
            if event.kind == "file_change":
                failures.clear()
                continue
            if event.kind != "tool_result":
                continue
            call = calls.get(event.data["call_id"])
            if call is None:
                continue
            key = (call.data["tool"], json.dumps(call.data["args"], sort_keys=True))
            if event.data["ok"]:
                failures.pop(key, None)
                continue
            steps = failures.setdefault(key, [])
            steps.append(event)
            if len(steps) == REPEAT_THRESHOLD:
                evidence = tuple(
                    Evidence(
                        item.step,
                        f"{call.data['tool']} 第 {index} 次相同调用失败",
                    )
                    for index, item in enumerate(steps, start=1)
                )
                return [
                    Finding(
                        rule_id=self.id,
                        category=self.category,
                        step=event.step,
                        summary=(
                            f"同一调用连续失败 {REPEAT_THRESHOLD} 次，"
                            "期间未修改代码或更换参数"
                        ),
                        evidence=evidence,
                        confidence=0.65,
                    )
                ]
        return []
