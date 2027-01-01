"""Ingest measured scores from the canonical long-format seed CSV."""
from __future__ import annotations

import csv
import math
import sqlite3
from pathlib import Path

from .db import get_or_create_model, get_or_create_version, set_measured_score

# without these a score could be shown without the credit its license asks for
ORIGIN = ("data_source", "source_url", "retrieved_at")


def ingest_csv(conn: sqlite3.Connection, path: str | Path) -> int:
    """Load seed CSV rows into the database. Returns the number of scores loaded.

    Expected columns: model_slug, model_name, benchmark, version, capability,
    unit, harness, score, data_source (an id of sources.json: where the score is
    from, under which license), source_url (its page there), retrieved_at;
    optional: release (the model's release date), label (the benchmark's display name), featured ("1": one of the benchmarks the site shows first),
    description (what the benchmark is about), tier (the score's quality tier, if
    not its source's)

    All rows are loaded or none. An error, naming the row: a score without its origin
    or that is not a fraction; a (model, benchmark version) twice, as which source wins
    is decided where the file is made, not by the order of its rows; and a benchmark
    version under two harnesses, since the site knows it by its name and version alone.
    """
    tiers = dict(conn.execute("SELECT id, tier FROM data_sources").fetchall())
    seen: set[tuple[int, int]] = set()
    harness: dict[tuple[str, str], str] = {}
    with open(path, newline="", encoding="utf-8") as fh, conn:     # conn: one transaction
        reader = csv.DictReader(fh)
        if missing := [c for c in ORIGIN if c not in (reader.fieldnames or ())]:
            raise ValueError(f"{path} has no column {', '.join(missing)}")
        for row in reader:
            board = (row["benchmark"], row["version"])
            what = f"{path}: {row['model_slug']} on {'/'.join(board)}"
            if missing := [c for c in ORIGIN if not row[c]]:
                raise ValueError(f"{what}: no {', '.join(missing)}")
            if row["data_source"] not in tiers:
                raise ValueError(f"{what}: {row['data_source']!r} is not in sources.json")
            score = float(row["score"])
            if not (math.isfinite(score) and 0 <= score <= 1):
                raise ValueError(f"{what}: {row['score']} is not a fraction in [0, 1]")
            if harness.setdefault(board, row["harness"]) != row["harness"]:
                raise ValueError(f"{what}: under two harnesses, {harness[board]} and {row['harness']}")
            model_id = get_or_create_model(
                conn, row["model_slug"], row["model_name"], row.get("release") or None
            )
            version_id = get_or_create_version(
                conn,
                row["benchmark"],
                row["version"],
                row["harness"],
                row["source_url"],
                row.get("capability") or "general",
                row.get("unit") or "fraction",
                row.get("label") or None,
                row.get("featured") == "1",
                row.get("description") or None,
            )
            if (model_id, version_id) in seen:
                raise ValueError(f"{path}: two scores for {row['model_slug']} on {row['benchmark']}/{row['version']}@{row['harness']}")
            seen.add((model_id, version_id))
            set_measured_score(
                conn,
                model_id,
                version_id,
                score,
                row["retrieved_at"],
                row["data_source"],
                row["source_url"],
                row.get("tier") or tiers[row["data_source"]],
            )
    return len(seen)
