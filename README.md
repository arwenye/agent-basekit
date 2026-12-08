This repo provides the foundational abstractions for general agents. Domain agents can be built on top.

## Failure attribution

Rule-based first-error attribution for failed agent traces. Rules read normalized events, never raw logs:

```
PYTHONPATH=src python3 -m failure_attribution tests/fixtures/traces/claim_without_run.json
```

- [Implementation](docs/failure-attribution/implementation.md) — data flow, interfaces, adding a rule
- [Capabilities and limits](docs/failure-attribution/capabilities.md) — signals, blind spots, calibration
