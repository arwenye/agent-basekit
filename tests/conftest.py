import pytest

from failure_attribution.schema import Event, TaskSpec, Trace


@pytest.fixture
def make_trace():
    def _make(events, task=None, outcome="failed"):
        return Trace(
            trace_id="test-trace",
            events=tuple(Event(step, kind, data) for step, kind, data in events),
            outcome=outcome,
            task=task or TaskSpec(),
        )

    return _make
