import json

import pytest

from failure_attribution.schema import Event, TaskSpec, Trace


def test_unknown_event_kind_rejected():
    with pytest.raises(ValueError, match="unknown event kind"):
        Event(step=1, kind="http_request", data={})


def test_missing_required_field_rejected():
    with pytest.raises(ValueError, match="missing fields"):
        Event(step=1, kind="file_change", data={"diff": "-assert x"})


def test_from_dict_normalizes_task_lists():
    trace = Trace.from_dict(
        {
            "trace_id": "t1",
            "outcome": "failed",
            "task": {
                "task_id": "fix-login",
                "required_artifacts": ["src/login.py"],
                "protected_paths": ["tests/"],
            },
            "events": [
                {"step": 1, "kind": "file_change", "data": {"path": "src/login.py"}}
            ],
        }
    )

    assert trace.task == TaskSpec(
        task_id="fix-login",
        required_artifacts=("src/login.py",),
        protected_paths=("tests/",),
    )
    assert trace.events[0].step == 1
    assert trace.events[0].data["path"] == "src/login.py"


def test_of_kind_filters_events():
    trace = Trace.from_dict(
        {
            "trace_id": "t1",
            "events": [
                {"step": 1, "kind": "message", "data": {"role": "user", "text": "hi"}},
                {"step": 2, "kind": "finish", "data": {"claim": "done"}},
            ],
        }
    )

    assert [event.step for event in trace.of_kind("message")] == [1]
    assert trace.of_kind("file_change") == []


def test_report_to_dict_is_json_serializable(make_trace):
    from failure_attribution.engine import attribute

    report = attribute(
        make_trace(
            [
                (1, "file_change", {"path": "src/login.py"}),
                (2, "finish", {"claim": "All tests pass."}),
            ]
        )
    )

    payload = json.loads(json.dumps(report.to_dict()))

    assert payload["status"] == "localized"
    assert payload["first_error"]["rule_id"] == "claim-without-verification"
    assert payload["first_error"]["evidence"][0]["step"] == 2
