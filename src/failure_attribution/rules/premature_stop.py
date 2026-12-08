from ..schema import Evidence, Finding, Trace


class PrematureStop:
    id = "premature-stop"
    category = "premature_stop"

    def check(self, trace: Trace) -> list[Finding]:
        finish = next(
            (event for event in reversed(trace.events) if event.kind == "finish"),
            None,
        )
        if finish is None:
            return []

        written = {change.data["path"] for change in trace.of_kind("file_change")}
        missing = [
            path for path in trace.task.required_artifacts if path not in written
        ]
        succeeded = [
            run.data["command"]
            for run in trace.of_kind("test_run")
            if run.data["exit_code"] == 0
        ]
        unrun = [
            command
            for command in trace.task.required_commands
            if not any(command in item for item in succeeded)
        ]
        if not missing and not unrun:
            return []

        parts = []
        if missing:
            parts.append("缺少产物 " + "、".join(missing))
        if unrun:
            parts.append("未成功执行 " + "、".join(unrun))
        summary = "任务结束但" + "；".join(parts)
        return [
            Finding(
                rule_id=self.id,
                category=self.category,
                step=finish.step,
                summary=summary,
                evidence=(Evidence(finish.step, summary),),
                confidence=0.8,
            )
        ]
