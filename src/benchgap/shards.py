"""The fits of a build split over several machines, for the daily job (update-data.yml).

A fit is a pure function of its paired scores, kept under a hash of them (cache.py). So a machine can
make some of the fits that the cache lacks, in any order and for a limited time, and hand them
over as a file of results (a part). The build then merges the parts into its cache, finds every
fit there and is the same as if it had made them all itself. A part that is lost or not
complete costs only time: the build, or the next day's, makes those fits.

    benchgap shards plan --cache DIR            what to start: a JSON list of {kind, shard}
    benchgap shards fit KIND I/N --cache DIR --part DIR --minutes M
    benchgap shards merge --cache DIR PART...
"""
from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import asdict
from pathlib import Path
from typing import Callable, Optional

from .cache import FitCache, fit_key
from .fit import MIN_PAIRS, _fit_pair, _pair_tasks, _xy
from .parallel import ipmap

KINDS = {"fit": False, "crossfit": True}    # the cache's name, as of the command -> across capabilities
BATCH = 64          # fits per process between two looks at the clock


def missing(conn: sqlite3.Connection, kind: str, cache: FitCache) -> dict[str, list]:
    """The pairs whose fits are not in the cache, by their key."""
    tasks = _pair_tasks(conn, MIN_PAIRS, cross=KINDS[kind])
    return {k: t[2] for t in tasks if (k := fit_key(*_xy(t[2]))) not in cache}


def mine(key: str, shard: int, of: int) -> bool:
    """Whether a fit is of this shard (from 1): by its key alone, so the machines need not agree on anything else."""
    return int(key[:12], 16) % of == shard - 1


def plan(conn: sqlite3.Connection, directory: Path, per_shard: int = 2500, most: int = 16) -> list[dict]:
    """The shards worth starting, at most `most`, of `per_shard` fits: none for a kind with few fits to make, which the build does by itself."""
    todo = {kind: len(missing(conn, kind, FitCache(directory, kind))) for kind in KINDS}
    # when there are more than `most` shards' worth, each does more
    per_shard = max(per_shard, -(-sum(todo.values()) // max(1, most - len(KINDS))))
    out = []
    for kind, n in todo.items():
        shards = -(-n // per_shard) if n > per_shard // 10 else 0
        out += [{"kind": kind, "shard": f"{i}/{shards}"} for i in range(1, shards + 1)]
    return out


def fit(conn: sqlite3.Connection, kind: str, shard: int, of: int, directory: Path, part: Path,
        seconds: float, jobs: Optional[int] = None, clock: Callable[[], float] = time.monotonic) -> tuple[int, int]:
    """Make this shard's missing fits until the time is over. Returns (made, left)."""
    import os

    end = clock() + seconds
    todo = [(k, pairs) for k, pairs in missing(conn, kind, FitCache(directory, kind)).items() if mine(k, shard, of)]
    size = BATCH * (jobs or os.cpu_count() or 1)
    out = FitCache(part, kind)
    made = 0
    while made < len(todo) and clock() < end:
        batch = todo[made:made + size]
        for (k, _), results in zip(batch, ipmap(_fit_pair, [pairs for _, pairs in batch], jobs)):
            out.put(k, [asdict(r) for r in results])
        made += len(batch)
        out.checkpoint()
        print(f"{made} of {len(todo)} fits", flush=True)
    return made, len(todo) - made


def merge(directory: Path, parts: list[Path]) -> dict[str, int]:
    """Add the parts' results to the cache. Returns how many were new, by kind."""
    new = {}
    for kind in KINDS:
        cache = FitCache(directory, kind)
        before = len(cache.earlier)
        for part in parts:
            if (file := Path(part) / f"{kind}.json").exists():
                try:
                    cache.earlier |= json.loads(file.read_text())
                except ValueError:      # cut off: its fits are made again
                    print(f"{file} cannot be read")
        new[kind] = len(cache.earlier) - before
        if new[kind]:
            cache.checkpoint()
    return new
