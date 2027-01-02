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
import hashlib
import json
import sqlite3
import statistics
import tempfile
from collections import defaultdict
from pathlib import Path

from benchgap.cache import FitCache
from benchgap.db import connect, init_db
from benchgap.fit import MAX_LOO_RMSE, MIN_PAIRS, MIN_R2, fit_mappings
from benchgap.gapfill import gapfill
from benchgap.holdout import estimates
from benchgap.ingest import ingest_csv
from benchgap.multivariate import fit_multimappings


GROUP = 15      # scores: the bias of fewer says little, and is not told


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


def place(scores: dict[int, float], others: list[dict[int, float]], target: int) -> float | None:
    """A model's place on a benchmark: of the models measured there, the share that it is ahead of on
    most of the other benchmarks they share (as many: half). None if there are fewer than five."""
    beaten = []
    for o in others:
        shared = (o.keys() & scores.keys()) - {target}
        if target in o and shared:
            won = sum((scores[v] > o[v]) - (scores[v] < o[v]) for v in shared)
            beaten.append(1 if won > 0 else 0 if won < 0 else 0.5)
    return sum(beaten) / len(beaten) if len(beaten) >= 5 else None


def estimate(conn: sqlite3.Connection, hidden: dict[str, dict[int, float]]) -> list[dict]:
    """Each hidden score next to its estimate from the model's other scores (None where the site
    would leave the gap) and the average of the models that were not removed.

    The site's own gapfill makes the estimates: for every hidden score it gets a model of its own,
    which has all the scores of the real one but that. Every score in the database is replaced."""
    names = dict(tuple(r) for r in conn.execute(
        "SELECT v.id, b.name FROM benchmark_versions v JOIN benchmarks b ON b.id = v.benchmark_id"))
    average = dict(tuple(r) for r in conn.execute(
        "SELECT version_id, AVG(value) FROM scores WHERE source = 'measured' GROUP BY version_id"))
    others = defaultdict(dict)      # (before their scores go)
    for model, version, value in conn.execute("SELECT model_id, version_id, value FROM scores WHERE source = 'measured'"):
        others[model][version] = value
    conn.execute("DELETE FROM scores")
    rows = {}
    for slug, scores in hidden.items():
        for target, value in scores.items():
            model = conn.execute("INSERT INTO models (slug) VALUES (?)", (f"{slug} without {target}",)).lastrowid
            conn.executemany(
                "INSERT INTO scores (model_id, version_id, value, source) VALUES (?, ?, ?, 'measured')",
                [(model, v, x) for v, x in scores.items() if v != target])
            rows[model, target] = {"model": slug, "benchmark": names[target], "measured": value,
                                   "estimate": None, "stated_error": None, "average": average.get(target),
                                   "place": place(scores, list(others.values()), target)}
    conn.commit()
    gapfill(conn)
    for k, e in estimates(conn).items():
        if k in rows:
            rows[k].update(estimate=e["value"], stated_error=e["loo"])
    return list(rows.values())


def summary(rows: list[dict]) -> dict:
    """In percentage points, over the scores that got an estimate."""
    done = [r for r in rows if r["estimate"] is not None]
    off = sorted(abs(r["estimate"] - r["measured"]) * 100 for r in done)
    if not off:
        return {"scores": len(rows), "estimated": 0}
    usual = [abs(r["average"] - r["measured"]) * 100 for r in done if r["average"] is not None]
    # are weak models estimated too high and strong ones too low? By the model's place on the benchmark
    bias = {name: [(r["estimate"] - r["measured"]) * 100 for r in done if r.get("place") is not None and low <= r["place"] <= high]
            for name, low, high in (("weakest", 0, 0.1), ("strongest", 0.9, 1))}
    return {
        "scores": len(rows),
        "estimated": len(done),
        "mean_bias_pp": round(sum((r["estimate"] - r["measured"]) * 100 for r in done) / len(done), 2),
        **{f"mean_bias_of_the_{name}_tenth_pp": round(sum(x) / len(x), 2) if len(x) >= GROUP else None for name, x in bias.items()},
        "mean_error_pp": round(sum(off) / len(off), 2),
        "median_error_pp": round(statistics.median(off), 2),
        "within_5_pp": round(sum(x <= 5 for x in off) / len(off), 3),
        "within_10_pp": round(sum(x <= 10 for x in off) / len(off), 3),
        # the ± the site shows, the calibration's leave-one-out error: of the lowest of many, so too small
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
    able = [m for m, n in scores.items() if n >= minimum and release[m] >= since]
    # by a hash of the name: a model that is new today changes at most one of those chosen, so the daily
    # job's test is of the same models as yesterday's, and finds their fits in its cache
    return sorted(able, key=lambda m: hashlib.sha256(f"{random_seed} {m}".encode()).digest())[:count]


def bad(s: dict) -> list[str]:
    """What is wrong with a summary: the limits are well outside what six runs of 20 removed models
    gave on the data of 2 January 2027 (a mean error of 5.6 to 6.2 pp, which is 0.40 to 0.52 of that of guessing
    the average; 51 to 57% within the ±; a bias below 1.1 pp, and up to 4.2 pp for a tenth)."""
    if not s["estimated"]:
        return ["no estimates"]
    return [why for why, wrong in {
        f"a mean error of {s['mean_error_pp']} pp": s["mean_error_pp"] > 8,
        f"{s['within_stated_error']:.0%} of the real scores within the ±": not 0.4 <= s["within_stated_error"] <= 0.7,
        "hardly better than guessing the average": s["mean_error_pp"] > 0.7 * (s["mean_error_of_the_average_pp"] or 100),
        f"a mean bias of {s['mean_bias_pp']:+} pp": abs(s["mean_bias_pp"]) > 3,
        **{f"a mean bias of {s[k] or 0:+} pp for the {name} tenth of a benchmark's models": abs(s[k] or 0) > 8
           for name in ("weakest", "strongest") for k in [f"mean_bias_of_the_{name}_tenth_pp"]},
    }.items() if wrong]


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
    p.add_argument("--own-cache", action="store_true", help="the cache is this test's alone: keep only the fits it used")
    p.add_argument("--output", type=Path, help="write every score, its estimate and the summary here (JSON)")
    p.add_argument("--summary", type=Path, help="append the summary to this file, in Markdown ($GITHUB_STEP_SUMMARY)")
    p.add_argument("--quiet", action="store_true", help="print the summary only")
    p.add_argument("--check", action="store_true", help="exit with 3 if the estimates are bad (bad())")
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
        # in a cache shared with a build, its fits of the full data are kept too
        keep = FitCache.save if a.own_cache else FitCache.checkpoint
        fits, multifits = FitCache(a.cache, "fit"), FitCache(a.cache, "multifit")
        fit_mappings(conn, cache=fits)
        keep(fits)
        fit_multimappings(conn, MIN_PAIRS, MIN_R2, MAX_LOO_RMSE, cache=multifits)
        keep(multifits)
        rows = estimate(conn, hidden)
        conn.close()

    for slug in [] if a.quiet else models:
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
    wrong = bad(result["summary"])
    if a.summary:
        with a.summary.open("a", encoding="utf-8") as f:
            f.write(f"### Estimates of {len(models)} models that were removed\n\n| | |\n| --- | --- |\n"
                    + "".join(f"| {k.replace('_', ' ')} | {v} |\n" for k, v in result["summary"].items())
                    + (f"\n**Bad: {'; '.join(wrong)}**\n" if wrong else "") + "\n")
    if wrong:
        print("the estimates are bad: " + "; ".join(wrong))
        if a.check:
            raise SystemExit(3)


if __name__ == "__main__":
    main()
