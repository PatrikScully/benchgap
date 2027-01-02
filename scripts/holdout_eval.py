#!/usr/bin/env python3
"""The end-to-end validation of the Method page: hide measured scores, fit everything again on
what is left, estimate the hidden ones and compare.

    python scripts/holdout_eval.py --db data/benchgap.db --cache .fit-cache --output src/benchgap/holdout_results.json

Five runs: three hide 15% of all measured scores, chosen at random (--seed and the two after it);
two cut 40 models that have at least 6 scores down to one score, and to two. Each is compared with
a matrix completion (rank-2 iterative SVD of the logits) and with the benchmark's average on the
same scores. The database must be a finished build: its estimates that the site shows give the mix of confidence levels
that 'reweighted' is for. It is copied, never changed.

The levels and the ± are the site's: reliability() of web/src/Snapshot.php, and the leave-one-out
error of the calibration that made the estimate.
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from benchgap.cache import FitCache
from benchgap.db import connect
from benchgap.fit import MAX_LOO_RMSE, MIN_PAIRS, MIN_R2, fit_mappings
from benchgap.gapfill import gapfill
from benchgap.holdout import estimates
from benchgap.multivariate import fit_multimappings
from benchgap.sources.publish import LISTED

LEVELS = ("high", "medium", "low")
MASK, MODELS, MIN_SCORES = 0.15, 40, 6


def level(e: dict) -> str:
    """Of an estimate (holdout.estimates), as Snapshot::reliability()."""
    base = sum(e["loo"] > limit for limit in (0.05, 0.10))
    return LEVELS[min(2, base + bool(e["extrapolated"]) + (e["n"] < 8) + (e["r2"] is not None and e["r2"] < 0.5))]


def hide(conn: sqlite3.Connection, scheme: str, seed: int, k: int | None) -> list[tuple[int, int, float]]:
    """Takes the scores to be estimated out of the database: (model, version, score)."""
    rows = conn.execute("SELECT model_id, version_id, value FROM scores WHERE source = 'measured' ORDER BY model_id, version_id").fetchall()
    rows, rng = [tuple(r) for r in rows], random.Random(seed)
    if scheme == "random":
        hidden = rng.sample(rows, int(len(rows) * MASK))
    else:
        by_model: dict[int, list] = {}
        for r in rows:
            by_model.setdefault(r[0], []).append(r)
        rich = [m for m, scores in by_model.items() if len(scores) >= MIN_SCORES]
        hidden = []
        for m in rng.sample(rich, min(MODELS, len(rich))):
            rng.shuffle(by_model[m])
            hidden += by_model[m][k:]
    conn.executemany("DELETE FROM scores WHERE model_id = ? AND version_id = ?", [r[:2] for r in hidden])
    conn.commit()
    return hidden


def completion(conn: sqlite3.Connection, rank: int = 2) -> dict[tuple[int, int], float]:
    """Every cell of a model with a score, by iterative SVD of the logits."""
    rows = conn.execute("SELECT model_id, version_id, value FROM scores WHERE source = 'measured'").fetchall()
    models, versions = sorted({r[0] for r in rows}), sorted({r[1] for r in rows})
    mi, vi = {m: i for i, m in enumerate(models)}, {v: i for i, v in enumerate(versions)}
    x = np.full((len(models), len(versions)), np.nan)
    for m, v, value in rows:
        x[mi[m], vi[v]] = min(max(value, 0.005), 0.995)
    known, logit = np.isfinite(x), np.log(x / (1 - x))
    z = np.where(known, logit, np.nanmean(logit, axis=0))
    for _ in range(50):
        u, s, vt = np.linalg.svd(z, full_matrices=False)
        low = (u[:, :rank] * s[:rank]) @ vt[:rank]
        z = np.where(known, logit, low)
    p = 1 / (1 + np.exp(-low))
    return {(m, v): float(p[i, j]) for m, i in mi.items() for v, j in vi.items()}


def stats(errors) -> dict:
    e = np.abs(np.array(list(errors), dtype=float))
    if not len(e):
        return {"n": 0}
    return {"mae_pp": round(float(e.mean()), 2), "rmse_pp": round(float(np.sqrt((e ** 2).mean())), 2),
            "p90_abs_pp": round(float(np.percentile(e, 90)), 2), "p99_abs_pp": round(float(np.percentile(e, 99)), 2),
            "max_abs_pp": round(float(e.max()), 2), "n": len(e)}


def evaluate(cells: list[dict], mix: dict[str, float]) -> dict:
    """The numbers of one run, or of several together. All errors in percentage points."""
    filled, refused = [c for c in cells if c["estimate"] is not None], [c for c in cells if c["estimate"] is None]

    def off(rows, by="estimate"):
        return [(c[by] - c["score"]) * 100 for c in rows if c[by] is not None]
    levels = {}
    for name in LEVELS:
        rows = [c for c in filled if c["level"] == name]
        if rows:
            levels[name] = {"n": len(rows), "claimed_rmse_pp": round(float(np.mean([c["loo"] for c in rows])) * 100, 2),
                            **{k: v for k, v in stats(off(rows)).items() if k not in ("n", "p99_abs_pp")}}
    weights = {name: mix[name] for name in levels}
    total = sum(weights.values())
    return {
        "n_masked": len(cells), "n_filled": len(filled), "n_refused": len(refused), "coverage": round(len(filled) / len(cells), 4),
        "pipeline": stats(off(filled)),
        "within_stated_error": round(float(np.mean([abs(c["estimate"] - c["score"]) <= c["loo"] for c in filled])), 4),
        "by_level": levels,
        "reweighted": {"mae_pp": round(sum(w * levels[name]["mae_pp"] for name, w in weights.items()) / total, 2),
                       "rmse_pp": round(float(np.sqrt(sum(w * levels[name]["rmse_pp"] ** 2 for name, w in weights.items()) / total)), 2)},
        "baselines": {"svd2_on_filled": stats(off(filled, "completion")), "svd2_on_refused": stats(off(refused, "completion")),
                      "mean_on_filled": stats(off(filled, "average"))},
        "warnings": {name: {k: v for k, v in stats(off(c for c in filled if bool(c["extrapolated"]) == is_out)).items() if k in ("n", "mae_pp")}
                     for name, is_out in (("extrapolated", True), ("not_extrapolated", False))},
    }


def run(db: Path, cache: Path | None, scheme: str, seed: int, k: int | None) -> list[dict]:
    """Every hidden score, with its estimate (None where the site would leave the gap) and the two simple guesses."""
    with tempfile.TemporaryDirectory() as tmp:
        conn = connect(Path(tmp) / "holdout.db")
        with sqlite3.connect(db) as built:
            built.backup(conn)
        for table in ("scores WHERE source = 'gapfilled'", "mapping_points", "mappings", "multi_mappings", "cross_mappings", "cross_multi_mappings"):
            conn.execute(f"DELETE FROM {table}")
        hidden = hide(conn, scheme, seed, k)
        fits, multifits = FitCache(cache, "fit"), FitCache(cache, "multifit")
        fit_mappings(conn, cache=fits)
        fit_multimappings(conn, MIN_PAIRS, MIN_R2, MAX_LOO_RMSE, cache=multifits)
        gapfill(conn)
        made = estimates(conn)
        average = {r[0]: r[1] for r in conn.execute("SELECT version_id, AVG(value) FROM scores WHERE source = 'measured' GROUP BY version_id")}
        completed = completion(conn)
        conn.close()
    cells = []
    for model, version, score in hidden:
        e = made.get((model, version))
        cells.append({"score": score, "estimate": e and e["value"], "average": average.get(version), "completion": completed.get((model, version)),
                      **({} if e is None else {"level": level(e), "loo": e["loo"], "extrapolated": e["extrapolated"]})})
    return cells


def headline(runs: list[dict], together: dict, retrieved: str) -> dict:
    """What the Method page says. 'together': the three random runs as one."""
    masks, sparse = [r for r in runs if r["scheme"] == "random"], {f"k{r['k']}": r for r in runs if r["scheme"] == "sparse"}

    def spread(values):
        return [round(float(np.mean(values)), 2), round(float(np.std(values, ddof=1)), 2)]
    return {
        "data_retrieved_at": retrieved,
        "n_runs": len(runs),
        "random_mae_pp": spread([r["pipeline"]["mae_pp"] for r in masks]),
        "random_coverage": [min(r["coverage"] for r in masks), max(r["coverage"] for r in masks)],
        "paired_diff_pp": spread([r["pipeline"]["mae_pp"] - r["baselines"]["svd2_on_filled"]["mae_pp"] for r in masks]),
        "by_level_mae_pp": {name: v["mae_pp"] for name, v in together["by_level"].items()},
        "label_inflation_rmse": {name: round(v["rmse_pp"] / v["claimed_rmse_pp"], 2) for name, v in together["by_level"].items()},
        "reweighted": together["reweighted"],
        "pipeline_vs_svd2_pct": round(100 * (1 - together["pipeline"]["mae_pp"] / together["baselines"]["svd2_on_filled"]["mae_pp"]), 1),
        "svd2_on_refused_mae_pp": together["baselines"]["svd2_on_refused"]["mae_pp"],
        "sparse_coverage": {k: r["coverage"] for k, r in sparse.items()},
        "sparse_mae_pp": {k: r["pipeline"]["mae_pp"] for k, r in sparse.items()},
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", type=Path, default=Path("data/benchgap.db"), help="a finished build")
    p.add_argument("--cache", type=Path, metavar="DIR", help="a fit cache, as of benchgap fit --cache")
    p.add_argument("--seed", type=int, default=20270101)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()

    conn = sqlite3.connect(args.db)
    mix = Counter(map(level, estimates(conn, f"s.version_id IN ({LISTED})").values()))
    retrieved = conn.execute("SELECT MAX(retrieved_at) FROM scores WHERE source = 'measured'").fetchone()[0]
    conn.close()
    mix = {name: mix[name] / sum(mix.values()) for name in LEVELS}
    runs, masks = [], []
    for scheme, seed, k in [("random", args.seed + i, None) for i in range(3)] + [("sparse", args.seed, 1), ("sparse", args.seed, 2)]:
        cells = run(args.db, args.cache, scheme, seed, k)
        masks += cells if scheme == "random" else []
        runs.append({"run_id": f"random-seed-{seed}" if scheme == "random" else f"sparse-k{k}", "scheme": scheme, "seed": seed, "k": k,
                     "mask_fraction": MASK if scheme == "random" else None, **evaluate(cells, mix)})
        print(runs[-1]["run_id"], runs[-1]["coverage"], runs[-1]["pipeline"], "within ±", runs[-1]["within_stated_error"], flush=True)
    args.output.write_text(json.dumps({
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "data_retrieved_at": retrieved[:10],
        "note": "Measured scores hidden, everything fitted again without them, and the hidden scores estimated. Three runs hide 15% of all scores"
                " at random, two cut 40 models with at least 6 scores down to one or two. Made by scripts/holdout_eval.py. Spreads are sample"
                " standard deviations over the three random runs; the levels, the stated error and the completion are over the three together.",
        "headline": headline(runs, evaluate(masks, mix), retrieved[:10]),
        "runs": runs}, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
