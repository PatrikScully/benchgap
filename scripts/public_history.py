#!/usr/bin/env python3
"""The harness-tax history without the pairs of the boards that may not be in git (sources/baseline.json).

Usage: python3 scripts/public_history.py data/harness_tax_history.jsonl
"""
import json
import sys
from pathlib import Path

BASELINE = Path(__file__).resolve().parent.parent / "src/benchgap/sources/baseline.json"


def main() -> None:
    carried = set(json.loads(BASELINE.read_text(encoding="utf-8"))["carried"]["benchmarks"])
    for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
        names = json.loads(line)["pair_id"].split(":", 1)[1].split("|")     # family:name|name
        if not carried & set(names):
            print(line)


if __name__ == "__main__":
    main()
