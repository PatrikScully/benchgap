#!/usr/bin/env python3
"""The harness-tax history without the pairs of the boards that may not be in git.

Usage: python3 scripts/public_history.py data/harness_tax_history.jsonl
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from benchgap.sources.baseline import artificial_analysis  # noqa: E402


def main() -> None:
    for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
        if not artificial_analysis(json.loads(line)["pair_id"].split(":", 1)[1].split("|")):    # family:name|name
            print(line)


if __name__ == "__main__":
    main()
