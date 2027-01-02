"""The end-to-end validation of the whole pipeline, stored in the database.

scripts/holdout_eval.py hides measured scores, fits everything again without them and compares
the estimates with the hidden scores. It takes a while and measures the method more than the day's
data, so it is run by hand when the method or the sources change. holdout_results.json ships with
the package (like the harness-tax seed registry), and ``benchgap holdout`` stores it again after
every database rebuild.
"""
from __future__ import annotations

import json
import sqlite3
from importlib import resources
from pathlib import Path
from typing import Optional

from .db import HOLDOUT_SCHEMA


def estimates(conn: sqlite3.Connection, where: str = "1") -> dict[tuple[int, int], dict]:
    """Every estimate by (model, version), with what its confidence and its ± go by: the error (loo), R² and
    number of models of the calibration that made it."""
    out = {}
    for model, version, value, told, metrics, n in map(tuple, conn.execute(
            "SELECT s.model_id, s.version_id, s.value, s.prediction_json, COALESCE(u.metrics_json, mm.metrics_json), COALESCE(u.n_points, mm.n_points)"
            " FROM scores s LEFT JOIN mappings u ON u.id = s.mapping_id LEFT JOIN multi_mappings mm ON mm.id = s.multi_mapping_id"
            f" WHERE s.source = 'gapfilled' AND {where}")):
        metrics = json.loads(metrics)
        out[model, version] = {"value": value, "loo": metrics["LOO_RMSE"], "r2": metrics["R2"], "n": n,
                               "extrapolated": json.loads(told)["extrapolated"]}
    return out


def load_results(path: Optional[Path] = None) -> dict:
    """The evaluation's results: the shipped condensed JSON, or a path."""
    if path is not None:
        text = Path(path).read_text(encoding="utf-8")
    else:
        text = (resources.files(__package__) / "holdout_results.json").read_text(encoding="utf-8")
    results = json.loads(text)
    if not results.get("runs") or "headline" not in results:
        raise ValueError(f"{path or 'holdout_results.json'}: no runs or headline")
    return results


def store(conn: sqlite3.Connection, path: Optional[Path] = None) -> list[dict]:
    """Replace the holdout_eval table with the results file's runs (plus the
    headline summary row). Returns the stored runs. A database from before the
    table existed gets it here."""
    results = load_results(path)
    conn.executescript(HOLDOUT_SCHEMA)
    conn.execute("DELETE FROM holdout_eval")
    rows = [("headline", "summary", json.dumps(results["headline"]))]
    for run in results["runs"]:
        rows.append((run["run_id"], run["scheme"], json.dumps(run)))
    conn.executemany(
        "INSERT INTO holdout_eval (run_id, scheme, summary_json) VALUES (?, ?, ?)", rows
    )
    conn.commit()
    return results["runs"]


def summary(conn: sqlite3.Connection) -> dict:
    """The stored results: the headline and the runs, parsed. Empty if never stored."""
    out: dict = {"headline": None, "runs": []}
    for run_id, _scheme, summary_json in conn.execute(
        "SELECT run_id, scheme, summary_json FROM holdout_eval ORDER BY id"
    ):
        parsed = json.loads(summary_json)
        if run_id == "headline":
            out["headline"] = parsed
        else:
            out["runs"].append(parsed)
    return out
