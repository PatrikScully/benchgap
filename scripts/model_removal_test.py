#!/usr/bin/env python3
"""How good are the estimates for a model the site has never seen? Remove whole models, fit
everything again without them, estimate each of their scores from their other ones, and compare
with the scores that were measured.

    python scripts/model_removal_test.py --models gpt-6-2-astra,claude-sonnet-5-6
    python scripts/model_removal_test.py --random 20 --released-since 2026-10-01 --output result.json

Reads data/seed/scores.csv (benchgap sources merge writes it; --seed for another file) and changes
nothing. All the fits are made again, which takes most of an hour on 4 cores; with --cache DIR,
those that the removed models had no part in are reused, and a run cut off midway carries on.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sqlite3
import tempfile
from pathlib import Path

from benchgap.cache import FitCache
from benchgap.db import connect, init_db
from benchgap.fit import MAX_LOO_RMSE, MIN_PAIRS, MIN_R2, fit_mappings
from benchgap.gapfill import gapfill
from benchgap.ingest import ingest_csv
from benchgap.multivariate import fit_multimappings
from benchgap.stated_error import StatedError


def remove(conn: sqlite3.Connection, models: list[str]) -> dict[str, dict[int, float]]:
    """The measured scores of the models, {model: {version id: score}}, deleted from the database."""
    hidden = {}
    for slug in models:
        row = conn.execute("SELECT id FROM models WHERE slug = ?", (slug,)).fetchone()
        if row is None:
            raise SystemExit(f"no model {slug!r} in the seed")
        hidden[slug] = dict(
            tuple(r) for r in conn.execute("SELECT version_id, value FROM scores WHERE model_id = ?", (row[0],)))
        conn.execute("DELETE FROM scores WHERE model_id = ?", (row[0],))
    conn.commit()
    return hidden


def estimate(conn: sqlite3.Connection, hidden: dict[str, dict[int, float]]) -> list[dict]:
    """Each hidden score next to its estimate from the model's other scores (None where the site
    would leave the gap) and the average of the models that were not removed.

    The site's own gapfill makes the estimates: for every hidden score it gets a model of its own,
    which has all the scores of the real one but that. Every score in the database is replaced."""
    names = dict(tuple(r) for r in conn.execute(
        "SELECT v.id, b.name FROM benchmark_versions v JOIN benchmarks b ON b.id = v.benchmark_id"))
    average = dict(tuple(r) for r in conn.execute(
        "SELECT version_id, AVG(value) FROM scores WHERE source = 'measured' GROUP BY version_id"))
    conn.execute("DELETE FROM scores")
    rows = {}
    for slug, scores in hidden.items():
        for target, value in scores.items():
            model = conn.execute("INSERT INTO models (slug) VALUES (?)", (f"{slug} without {target}",)).lastrowid
            conn.executemany(
                "INSERT INTO scores (model_id, version_id, value, source) VALUES (?, ?, ?, 'measured')",
                [(model, v, x) for v, x in scores.items() if v != target])
            rows[model, target] = {"model": slug, "benchmark": names[target], "measured": value,
                                   "estimate": None, "stated_error": None, "average": average.get(target)}
    conn.commit()
    gapfill(conn)
    for model, target, value, metrics in conn.execute(
            "SELECT s.model_id, s.version_id, s.value, COALESCE(m.metrics_json, mm.metrics_json) FROM scores s"
            " LEFT JOIN mappings m ON m.id = s.mapping_id LEFT JOIN multi_mappings mm ON mm.id = s.multi_mapping_id"
            " WHERE s.source = 'gapfilled'"):
        row = rows.get((model, target))
        if row is not None:
            fit = json.loads(metrics)
            row["estimate"], row["stated_error"] = value, StatedError.of(fit["LOO_RMSE"], fit["n"])
    return list(rows.values())


def summary(rows: list[dict]) -> dict:
    """In percentage points, over the scores that got an estimate."""
    done = [r for r in rows if r["estimate"] is not None]
    off = sorted(abs(r["estimate"] - r["measured"]) * 100 for r in done)
    if not off:
        return {"scores": len(rows), "estimated": 0}
    usual = [abs(r["average"] - r["measured"]) * 100 for r in done if r["average"] is not None]
    return {
        "scores": len(rows),
        "estimated": len(done),
        "mean_error_pp": round(sum(off) / len(off), 2),
        "median_error_pp": round((off[(len(off) - 1) // 2] + off[len(off) // 2]) / 2, 2),
        "within_5_pp": round(sum(x <= 5 for x in off) / len(off), 3),
        "within_10_pp": round(sum(x <= 10 for x in off) / len(off), 3),
        # the ± the site shows (stated_error.py) is made to be near 0.68
        "within_stated_error": round(
            sum(abs(r["estimate"] - r["measured"]) <= r["stated_error"] for r in done) / len(done), 3),
        # what guessing the benchmark's average would give: the estimates have to beat it
        "mean_error_of_the_average_pp": round(sum(usual) / len(usual), 2) if usual else None,
    }


def choose(seed: Path, count: int, since: str, minimum: int, random_seed: int) -> list[str]:
    scores, release = {}, {}
    with seed.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            scores[r["model_slug"]] = scores.get(r["model_slug"], 0) + 1
            release[r["model_slug"]] = r["release"] or release.get(r["model_slug"], "")
    able = sorted(m for m, n in scores.items() if n >= minimum and release[m] >= since)
    return random.Random(random_seed).sample(able, min(count, len(able)))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = p.add_mutually_exclusive_group(required=True)
    what.add_argument("--models", help="the models to remove, by slug, separated by commas")
    what.add_argument("--random", type=int, metavar="N", help="remove N models chosen at random")
    p.add_argument("--released-since", default="", metavar="DATE", help="with --random: only models released since")
    p.add_argument("--min-scores", type=int, default=10, help="with --random: only models with this many scores (10)")
    p.add_argument("--random-seed", type=int, default=1)
    p.add_argument("--seed", type=Path, default=Path("data/seed/scores.csv"))
    p.add_argument("--cache", type=Path, metavar="DIR", help="a fit cache, as of benchgap fit --cache")
    p.add_argument("--output", type=Path, help="write every score, its estimate and the summary here (JSON)")
    a = p.parse_args()
    models = a.models.split(",") if a.models else choose(
        a.seed, a.random, a.released_since, a.min_scores, a.random_seed)
    if not models:
        raise SystemExit("no model fits these conditions")

    with tempfile.TemporaryDirectory() as tmp:
        conn = connect(Path(tmp) / "test.db")
        init_db(conn)
        ingest_csv(conn, a.seed)
        hidden = remove(conn, models)
        print(f"removed {len(models)} models with {sum(map(len, hidden.values()))} scores; fitting without them")
        # checkpoint, not save: the cache keeps its fits of the full data
        fits, multifits = FitCache(a.cache, "fit"), FitCache(a.cache, "multifit")
        fit_mappings(conn, cache=fits)
        fits.checkpoint()
        fit_multimappings(conn, MIN_PAIRS, MIN_R2, MAX_LOO_RMSE, cache=multifits)
        multifits.checkpoint()
        rows = estimate(conn, hidden)
        conn.close()

    for slug in models:
        print(f"\n{slug}")
        mine = [r for r in rows if r["model"] == slug]
        for r in sorted(mine, key=lambda r: r["benchmark"]):
            if r["estimate"] is None:
                print(f"  {r['benchmark']:40} measured {r['measured']:6.1%}   no estimate")
            else:
                print(f"  {r['benchmark']:40} measured {r['measured']:6.1%}   estimate {r['estimate']:6.1%}"
                      f"   off by {abs(r['estimate'] - r['measured']) * 100:4.1f} pp")
    result = {"models": models, "summary": summary(rows), "scores": rows}
    print()
    for name, value in result["summary"].items():
        print(f"{name:30} {value}")
    if a.output:
        a.output.write_text(json.dumps(result, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
