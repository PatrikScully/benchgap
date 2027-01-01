"""The sources of measured scores, fetched every day and merged onto the frozen baseline.

Each source of sources.json has an adapter here, the module named like its id
('models-dev' -> models_dev.py), which turns the source's files into rows
(rows.Row) and nothing else. The steps around it are the same for all:

- run.fetch: each enabled source on its own: fetch, check against its last good
  rows (checks.py), keep (store.py). A source that fails keeps its last good
  rows, and never stops the others.
- merge.merge: every source's rows matched to the site's models (identity.py) and
  merged onto the baseline (baseline.py) into the seed CSV.
- publish.py: the checks before a load, and what is kept after it.

An adapter module has:

    ID          its id in sources.json
    MIN_ROWS    fewer rows than this on a first run mean something is wrong
    CONTINUES   the site's benchmarks it continues, same test and same publisher:
                there its score replaces the frozen one. Anywhere else a source
                only adds the scores that are missing
    BOARDS      the new benchmarks it brings, by name (rows.Board)
    fetch(client, context) -> list[Row]

epoch.py is the one to read first.
"""
from __future__ import annotations

import importlib
import json
from importlib import resources
from types import ModuleType


def config() -> dict:
    """sources.json."""
    return json.loads((resources.files("benchgap") / "sources.json").read_text(encoding="utf-8"))


def registry() -> dict[str, dict]:
    """The entries of sources.json by id, in its order."""
    return {s["id"]: s for s in config()["sources"]}


def adapters() -> dict[str, ModuleType]:
    """The adapters of the sources fetched daily, by id, in the registry's order."""
    return {
        sid: importlib.import_module(f"{__name__}.{sid.replace('-', '_')}")
        for sid, s in registry().items() if s["enabled"] and not s["frozen"]
    }
