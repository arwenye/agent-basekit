This repo provides the foundational abstractions for general agents. Domain agents can be built on top.

## Logger

What an agent must record at each stage, and how to use those records. Each module is independent and testable on its own.

### String chain

Locate the first hop that changed a string as it passed through the agent, and classify why.

```python
from logger.string_chain import Hop, locate

d = locate([
    Hop("source_bytes", path.read_bytes(), encoding="bytes"),
    Hop("context", context_snapshot),
    Hop("model_output", raw_model_text),
    Hop("argument", args["old_string"], encoding="json"),
])
d.first_mismatch, d.kind, d.suspect
```

- [Implementation](docs/logger/string-chain/implementation.md) — data flow, chain contract, mode resolution
- [Capabilities and limits](docs/logger/string-chain/capabilities.md) — divergence kinds, blind spots, calibration
- [Logger design notes](docs/logger/design.md) — what each hop must record and why

## Failure attribution

Rule-based first-error attribution for failed agent traces. Rules read normalized events, never raw logs:

```
PYTHONPATH=src python3 -m failure_attribution tests/fixtures/traces/claim_without_run.json
```

- [Implementation](docs/failure-attribution/implementation.md) — data flow, interfaces, adding a rule
- [Capabilities and limits](docs/failure-attribution/capabilities.md) — signals, blind spots, calibration
