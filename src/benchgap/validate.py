"""Is every number right? Checks of a finished build, and of a site that shows it.

run(): the database against the seed it was built from, and every estimate made once more from the
measured scores and the stored calibrations, without gapfill.py. site(): what a site's public API
answers, score by score, against the database it should show. The daily job runs the first before
anything is published, and the second on a rehearsal site and on benchgap.net after a load.

Whether the estimates are good is another question: scripts/model_removal_test.py.
"""
from __future__ import annotations

import csv
import json
import math
import sqlite3
import time
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from .fit import gate_failure
from .fitting import predict
from .multivariate import predict_mv
from .sources.publish import LISTED

SAME = 1e-9
SHOWN = 2e-6        # the API rounds a score to 6 digits
REACH = 1.0         # as gapfill.REACH, written again on purpose


@dataclass(frozen=True)
class Check:
    what: str
    ok: bool
    found: str


class Fit(NamedTuple):
    """A stored calibration, from one benchmark or several."""
    error: tuple[float, float]      # leave-one-out, which decides; equal ones, on its own points
    made_by: tuple[str, int]        # the column of scores that names it, and its id
    method: str
    params: dict
    inputs: list[int]
    ranges: list[tuple[float, float]]

    def reaches(self, scores: dict[int, float]) -> bool:
        """Whether a model with these scores gets an estimate from it."""
        return all(v in scores and lo - REACH * (hi - lo) <= scores[v] <= hi + REACH * (hi - lo) for v, (lo, hi) in zip(self.inputs, self.ranges))

    def says(self, xs: list[float]) -> float:
        one = self.made_by[0] == "mapping_id"
        return float((predict(self.method, self.params, xs) if one else predict_mv(self.method, self.params, [xs]))[0])


def markdown(checks: list[Check]) -> str:
    return "\n".join(["| check | result | |", "| --- | --- | --- |",
                      *(f"| {c.what} | {c.found} | {'ok' if c.ok else '**FAILED**'} |" for c in checks)]) + "\n"


def _none(what: str, bad: list, of: int) -> Check:
    """A check that nothing is wrong: how many were looked at, or the first ones that are wrong."""
    return Check(what, not bad and of > 0, f"{len(bad)} of {of} wrong: {'; '.join(map(str, bad[:3]))}" if bad else f"{of} checked")


def run(conn: sqlite3.Connection, seed: Path) -> list[Check]:
    return [*measured(conn, seed), *estimates(conn)]


def measured(conn: sqlite3.Connection, seed: Path) -> list[Check]:
    """Every score of the seed is in the database once, unchanged and with its origin, and no other."""
    with seed.open(newline="", encoding="utf-8") as f:
        want = {(r["model_slug"], r["benchmark"], r["version"], r["harness"]): r for r in csv.DictReader(f)}
    have = {tuple(r[:4]): r for r in map(tuple, conn.execute(
        "SELECT m.slug, b.name, v.version, v.harness, s.value, s.data_source, s.source_url, s.tier FROM scores s"
        " JOIN models m ON m.id = s.model_id JOIN benchmark_versions v ON v.id = s.version_id"
        " JOIN benchmarks b ON b.id = v.benchmark_id WHERE s.source = 'measured'"))}
    n = conn.execute("SELECT COUNT(*) FROM scores WHERE source = 'measured'").fetchone()[0]
    wrong = [k for k in want.keys() & have.keys() if abs(float(want[k]["score"]) - have[k][4]) > SAME
             or tuple(want[k][c] for c in ("data_source", "source_url", "tier")) != have[k][5:]]
    return [
        Check("the measured scores are those of the merged sources", want.keys() == have.keys() and n == len(want),
              f"{len(want)} in the seed, {n} in the database, {len(want.keys() ^ have.keys())} in only one"),
        _none("their values, sources, links and tiers", wrong, len(want)),
    ]


def estimates(conn: sqlite3.Connection) -> list[Check]:
    """Every estimate, made again through the best calibration that the model has the scores for."""
    score: dict[int, dict[int, float]] = defaultdict(dict)
    for model, version, value in conn.execute("SELECT model_id, version_id, value FROM scores WHERE source = 'measured'"):
        score[model][version] = value
    capability = dict(tuple(r) for r in conn.execute(
        "SELECT v.id, b.capability FROM benchmark_versions v JOIN benchmarks b ON b.id = v.benchmark_id"))

    fits: dict[int, list[Fit]] = defaultdict(list)      # by the benchmark they lead to
    bad_fits = []
    for kind, rows in (
        ("mapping_id", conn.execute("SELECT id, to_version_id, method, params_json, metrics_json, n_points, from_version_id, train_range_json FROM mappings")),
        ("multi_mapping_id", conn.execute("SELECT id, to_version_id, method, params_json, metrics_json, n_points, feature_version_ids_json, train_ranges_json FROM multi_mappings")),
    ):
        for id_, target, method, params, metrics, n, inputs, ranges in map(tuple, rows):
            metrics, ranges = json.loads(metrics), json.loads(ranges)
            if kind == "mapping_id":
                inputs, ranges = [inputs], [(ranges["x_min"], ranges["x_max"])]
            else:
                inputs = json.loads(inputs)
                ranges = [tuple(ranges[str(v)]) for v in inputs]
            fits[target].append(Fit((metrics["LOO_RMSE"], metrics["RMSE"]), (kind, id_), method, json.loads(params), inputs, ranges))
            # the models it was fitted on, counted again. One of several benchmarks can have fewer than it
            # could: the lasso that chose them ran on the models that also have those it then left out
            shared = sum(target in s and all(v in s for v in inputs) for s in score.values())
            if gate_failure(metrics) or any(capability[v] != capability[target] for v in inputs) or target in inputs \
                    or not (n <= shared if kind == "multi_mapping_id" else n == shared):
                bad_fits.append(f"{kind} {id_}")
    stored = {(r[0], r[1]): r[2:] for r in map(tuple, conn.execute(
        "SELECT model_id, version_id, value, prediction_json, mapping_id, multi_mapping_id FROM scores WHERE source = 'gapfilled'"))}

    wrong, badly_told, lost, seen = [], [], [], 0
    for target, candidates in fits.items():
        for model, mine in score.items():
            if target in mine:
                continue
            able = [fit for fit in candidates if fit.reaches(mine)]
            if not able:
                continue
            seen += 1
            name = f"model {model} on {target}"
            row = stored.pop((model, target), None)
            if row is None:
                lost.append(name)
                continue
            value, made, used = row[0], json.loads(row[1]), ("mapping_id", row[2]) if row[2] is not None else ("multi_mapping_id", row[3])
            # the best one; of several that are equally good, the one it says it used
            least = min(fit.error for fit in able)
            best = [fit for fit in able if fit.error == least]
            fit = next((fit for fit in best if fit.made_by == used), best[0])
            xs = [mine[v] for v in fit.inputs]
            want = fit.says(xs)
            if abs(want - value) > SAME or not 0 <= value <= 1:
                wrong.append(name)      # (no values: the log is public, and some may not be handed on)
            told = {str(made["input_version_id"]): made["input_score"]} if made["kind"] == "uni" else made["input_scores"]
            if fit.made_by != used or made["method"] != fit.method or told != {str(v): x for v, x in zip(fit.inputs, xs)} \
                    or made["extrapolated"] != any(not lo <= x <= hi for x, (lo, hi) in zip(xs, fit.ranges)):
                badly_told.append(name)
    return [
        _none("every calibration passes the quality gate, in one capability, on all models it can have", bad_fits, sum(map(len, fits.values()))),
        _none("every estimate, made again from its calibration", wrong, seen),
        _none("their calibration, its inputs and extrapolation", badly_told, seen),
        Check("no estimate is missing, or has no calibration", not lost and not stored, f"{len(lost)} missing, {len(stored)} without one"),
    ]


def _get(url: str, tries: int = 4, wait: float = 10.0) -> dict:
    for left in reversed(range(tries)):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "python-data-client/1.0"}), timeout=180) as r:
                return json.loads(r.read())
        except (OSError, ValueError):
            if not left:
                raise
            time.sleep(wait)
    raise AssertionError


def site(conn: sqlite3.Connection, url: str) -> list[Check]:
    """Every score, estimate and ± that the API at this address gives, against the database."""
    want = {}
    for slug, name, version, value, source, origin, metrics in map(tuple, conn.execute(
        "SELECT m.slug, b.name, v.version, s.value, s.source, s.data_source, COALESCE(u.metrics_json, mm.metrics_json)"
        " FROM scores s JOIN models m ON m.id = s.model_id JOIN benchmark_versions v ON v.id = s.version_id"
        " JOIN benchmarks b ON b.id = v.benchmark_id LEFT JOIN mappings u ON u.id = s.mapping_id"
        " LEFT JOIN multi_mappings mm ON mm.id = s.multi_mapping_id"
        f" WHERE s.version_id IN ({LISTED})")):
        error = json.loads(metrics)["LOO_RMSE"] if metrics else None
        want[slug, f"{name}/{version}"] = (value, "estimated" if source == "gapfilled" else "measured", origin, error)
    got = _get(f"{url.rstrip('/')}/api/v1/scores.json")
    rows = {(s["model"], s["benchmark"]): s for s in got["scores"]}
    wrong, errors = [], []
    for k in want.keys() & rows.keys():
        value, source, origin, error = want[k]
        r = rows[k]
        if abs(r["score"] - value) > SHOWN or r["source"] != source or (r["provenance"] or {}).get("source") != origin:
            wrong.append(f"{k[0]} on {k[1]}")
        if error is not None and not math.isclose(r["estimate"]["error_pp"], error * 100, abs_tol=0.0051):
            errors.append(f"{k[0]} on {k[1]}")
    counts = Counter(w[1] for w in want.values())
    listed = len(conn.execute(LISTED).fetchall())
    return [
        Check("the site has the scores of this build", want.keys() == rows.keys() and len(rows) == len(got["scores"]),
              f"{len(want)} in the build, {len(got['scores'])} on the site, {len(want.keys() ^ rows.keys())} in only one"),
        _none("their values and sources", wrong, len(rows)),
        _none("the ± of the estimates", errors, counts["estimated"]),
        Check("its counts", (got["counts"]["measured"], got["counts"]["estimated"], got["counts"]["benchmarks"])
              == (counts["measured"], counts["estimated"], listed), json.dumps({k: got["counts"][k] for k in ("models", "benchmarks", "measured", "estimated")}).replace('"', "")),
    ]
