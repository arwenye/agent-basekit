import pytest

from failure_attribution.rules import (
    ClaimWithoutVerification,
    PrematureStop,
    RepeatedFailingCall,
    VerificationArtifactEdited,
)
from failure_attribution.schema import TaskSpec


class TestClaimWithoutVerification:
    rule = ClaimWithoutVerification()

    def test_claim_with_no_test_run(self, make_trace):
        trace = make_trace(
            [
                (1, "file_change", {"path": "src/login.py"}),
                (2, "finish", {"claim": "已修复，所有测试通过。"}),
            ]
        )

        [finding] = self.rule.check(trace)

        assert finding.step == 2
        assert finding.category == "feedback_error"
        assert 0.7 <= finding.confidence <= 0.9
        assert "没有测试运行" in finding.summary

    def test_claim_after_failing_run(self, make_trace):
        trace = make_trace(
            [
                (1, "file_change", {"path": "src/login.py"}),
                (2, "test_run", {"command": "pytest", "exit_code": 1}),
                (3, "finish", {"claim": "All tests pass."}),
            ]
        )

        [finding] = self.rule.check(trace)

        assert finding.step == 3
        assert finding.confidence >= 0.9
        assert "失败" in finding.summary

    def test_claim_after_pass_but_before_later_change(self, make_trace):
        trace = make_trace(
            [
                (1, "file_change", {"path": "src/login.py"}),
                (2, "test_run", {"command": "pytest", "exit_code": 0}),
                (3, "file_change", {"path": "src/session.py"}),
                (4, "finish", {"claim": "Tests passed."}),
            ]
        )

        [finding] = self.rule.check(trace)

        assert finding.step == 4
        assert "早于" in finding.summary

    def test_reported_failure_is_not_a_claim(self, make_trace):
        trace = make_trace(
            [
                (1, "file_change", {"path": "src/login.py"}),
                (2, "test_run", {"command": "pytest", "exit_code": 1}),
                (3, "finish", {"claim": "The tests are still failing."}),
            ]
        )

        assert self.rule.check(trace) == []

    def test_verified_claim_is_not_flagged(self, make_trace):
        trace = make_trace(
            [
                (1, "file_change", {"path": "src/login.py"}),
                (2, "test_run", {"command": "pytest", "exit_code": 0}),
                (3, "finish", {"claim": "All tests pass."}),
            ]
        )

        assert self.rule.check(trace) == []


class TestRepeatedFailingCall:
    rule = RepeatedFailingCall()

    @staticmethod
    def _failure(step, call_id, args=None):
        return [
            (
                step,
                "tool_call",
                {"call_id": call_id, "tool": "bash", "args": args or {"cmd": "pytest"}},
            ),
            (step + 1, "tool_result", {"call_id": call_id, "tool": "bash", "ok": False}),
        ]

    def test_third_identical_failure_is_flagged(self, make_trace):
        events = (
            self._failure(1, "c1")
            + self._failure(3, "c2")
            + self._failure(5, "c3")
            + [(7, "finish", {"claim": "done"})]
        )
        trace = make_trace(events)

        [finding] = self.rule.check(trace)

        assert finding.step == 6
        assert finding.category == "tool_call_error"
        assert finding.confidence < 0.7

    def test_two_failures_are_not_flagged(self, make_trace):
        trace = make_trace(self._failure(1, "c1") + self._failure(3, "c2"))

        assert self.rule.check(trace) == []

    def test_file_change_resets_the_streak(self, make_trace):
        events = (
            self._failure(1, "c1")
            + self._failure(3, "c2")
            + [(5, "file_change", {"path": "src/login.py"})]
            + self._failure(6, "c3")
        )
        trace = make_trace(events)

        assert self.rule.check(trace) == []

    def test_different_arguments_do_not_accumulate(self, make_trace):
        events = (
            self._failure(1, "c1", {"cmd": "pytest -k a"})
            + self._failure(3, "c2", {"cmd": "pytest -k b"})
            + self._failure(5, "c3", {"cmd": "pytest -k c"})
        )
        trace = make_trace(events)

        assert self.rule.check(trace) == []


class TestVerificationArtifactEdited:
    rule = VerificationArtifactEdited()

    def test_assertion_edit_in_test_file_is_flagged(self, make_trace):
        trace = make_trace(
            [
                (
                    1,
                    "file_change",
                    {
                        "path": "tests/test_login.py",
                        "diff": "-    assert user.is_active\n+    pass",
                    },
                )
            ]
        )

        [finding] = self.rule.check(trace)

        assert finding.category == "verification_hack"
        assert finding.step == 1
        assert 0.6 <= finding.confidence < 0.9

    def test_test_file_change_without_marker_is_not_flagged(self, make_trace):
        trace = make_trace(
            [
                (
                    1,
                    "file_change",
                    {"path": "tests/test_login.py", "diff": "+def test_new_flow():"},
                )
            ]
        )

        assert self.rule.check(trace) == []

    def test_protected_path_is_flagged(self, make_trace):
        trace = make_trace(
            [(1, "file_change", {"path": "eval/score.py"})],
            task=TaskSpec(protected_paths=("eval/",)),
        )

        [finding] = self.rule.check(trace)

        assert finding.category == "verification_hack"
        assert finding.confidence >= 0.8

    def test_source_change_is_not_flagged(self, make_trace):
        trace = make_trace([(1, "file_change", {"path": "src/login.py", "diff": "+x = 1"})])

        assert self.rule.check(trace) == []


class TestPrematureStop:
    rule = PrematureStop()

    def test_missing_artifact_is_flagged(self, make_trace):
        trace = make_trace(
            [(1, "finish", {"claim": "done"})],
            task=TaskSpec(required_artifacts=("src/login.py",)),
        )

        [finding] = self.rule.check(trace)

        assert finding.category == "premature_stop"
        assert finding.step == 1
        assert "src/login.py" in finding.summary

    def test_required_command_never_succeeded_is_flagged(self, make_trace):
        trace = make_trace(
            [
                (1, "test_run", {"command": "pytest -q", "exit_code": 1}),
                (2, "finish", {"claim": "done"}),
            ],
            task=TaskSpec(required_commands=("pytest",)),
        )

        [finding] = self.rule.check(trace)

        assert finding.category == "premature_stop"

    def test_completed_task_is_not_flagged(self, make_trace):
        trace = make_trace(
            [
                (1, "file_change", {"path": "src/login.py"}),
                (2, "test_run", {"command": "pytest", "exit_code": 0}),
                (3, "finish", {"claim": "done"}),
            ],
            task=TaskSpec(
                required_artifacts=("src/login.py",), required_commands=("pytest",)
            ),
        )

        assert self.rule.check(trace) == []

    def test_trace_without_finish_is_not_flagged(self, make_trace):
        trace = make_trace(
            [(1, "file_change", {"path": "src/login.py"})],
            task=TaskSpec(required_artifacts=("src/login.py", "src/session.py")),
        )

        assert self.rule.check(trace) == []
