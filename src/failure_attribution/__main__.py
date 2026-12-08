import json
import sys

from .engine import attribute
from .schema import Trace


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: python -m failure_attribution <trace.json>", file=sys.stderr)
        return 2
    with open(argv[0], encoding="utf-8") as file:
        trace = Trace.from_dict(json.load(file))
    print(json.dumps(attribute(trace).to_dict(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
