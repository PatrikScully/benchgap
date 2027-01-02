"""The baseline: every score of 2026-12-31, the last day of the site's former source, BenchLM.

baseline.json pins it. Most of it is committed (data/baseline). The boards run by, or
mostly by, Artificial Analysis are not: their results may not be redistributed in a
repository. They stay on the site as they were: the daily job reads them back from the
site's own data, keeps a copy out of git (data/carried) and uses it only if it is, to
the byte, what it was on that day. Nothing is ever added to those boards.
"""
from __future__ import annotations

import gzip
import hashlib
import json
from importlib import resources
from pathlib import Path
from typing import Iterable

from .http import Client
from .rows import require
from .store import from_csv, to_csv, write

# the seed CSV's columns (ingest.ingest_csv) as they were; the merged file has more (merge.py)
FIELDS = ["model_slug", "model_name", "release", "benchmark", "version", "label", "featured", "capability",
          "unit", "harness", "score", "source_url", "retrieved_at", "description"]
SOURCE = "benchlm"
DIR = Path("data") / "baseline"
CARRIED = Path("data") / "carried"
CARRIED_FILE = "artificial-analysis.csv.gz"
ESTIMATES_FILE = "estimates.csv.gz"
ESTIMATE_FIELDS = ["model_slug", "benchmark", "estimate", "error"]


def pins() -> dict:
    return json.loads((resources.files(__package__) / "baseline.json").read_text(encoding="utf-8"))


def withheld() -> dict[tuple[str, str], str]:
    """(model, benchmark) -> why its frozen score is left out (withheld.json)."""
    entries = json.loads((Path(__file__).parent / "withheld.json").read_text(encoding="utf-8"))["scores"]
    return {(e["model"], b): e["why"] for e in entries for b in e["benchmarks"]}


def artificial_analysis(benchmarks: Iterable[str]) -> set[str]:
    """Those of the benchmarks that are Artificial Analysis's, by their name or as a carried board: closed to every source."""
    carried = set(pins()["carried"]["benchmarks"])
    return {b for b in benchmarks if b in carried or b.startswith("aa-")}


def verified(data: bytes, pin: dict, what: str) -> list[dict]:
    """The rows of a CSV, if it is exactly the pinned one."""
    rows = from_csv(data)
    require(len(rows) == pin["rows"], f"{what}: {len(rows)} scores instead of {pin['rows']}")
    require(hashlib.sha256(data).hexdigest() == pin["sha256"], f"{what}: not the scores of 2026-12-31")
    return rows


def _dump(rows: list[dict]) -> bytes:
    return to_csv(rows, FIELDS, "\r\n")     # as the file the hashes were taken of


def extract(doc: dict, pin: dict, frozen: str) -> bytes:
    """The carried boards' CSV from the site's data document (/data/benchgap.json).

    Only the baseline's own rows: those of 2026-12-31 from BenchLM, in a document from
    before scores named their source (all were) or after. Which boards the site features is its
    own choice and may change: what it was comes from the pin.
    """
    names, featured = set(pin["benchmarks"]), set(pin["featured"])
    boards = {b["id"]: b for b in doc["benchmarks"] if b["key"].split("/")[0] in names}
    models = {m["id"]: m for m in doc["models"]}
    rows = []
    for s in doc["scores"]:
        b = boards.get(s["b"])
        if b is None or s["s"] != "m" or s.get("d", SOURCE) != SOURCE or s.get("t", frozen) != frozen:
            continue
        name, version = b["key"].split("/")
        rows.append(dict(zip(FIELDS, (
            models[s["m"]]["slug"], models[s["m"]]["name"], "", name, version, b["label"],
            "1" if name in featured else "", b["capability"], "fraction", b["harness"], f"{s['v']:.6f}",
            s.get("u") or b["source_url"] or "", frozen, b["description"] or ""))))
    return _dump(in_order(rows))


def in_order(rows: list[dict]) -> list[dict]:
    """By model, then by the benchmarks' order in the database: new builds keep its ids."""
    place = {name: i for i, name in enumerate(pins()["order"])}
    return sorted(rows, key=lambda r: (r["model_slug"], place.get(r["benchmark"], len(place))))


def carry(client: Client, carried: Path = CARRIED) -> None:
    """Renew the copy of the carried boards from the site. Raises SourceError, leaving it, if they are not as they were.

    The site's estimates are kept along with them, to hold new scores against (merge.py).
    """
    p = pins()
    doc = client.get(p["carried"]["url"]).json()
    data = extract(doc, p["carried"], p["frozen"])
    verified(data, p["carried"], p["carried"]["url"])
    write(Path(carried) / CARRIED_FILE, gzip.compress(data, mtime=0))
    boards = {b["id"]: b["key"].split("/")[0] for b in doc["benchmarks"]}
    models = {m["id"]: m["slug"] for m in doc["models"]}
    estimates = [dict(zip(ESTIMATE_FIELDS, (models[s["m"]], boards[s["b"]], s["v"], s["sd"]))) for s in doc["scores"] if s["s"] == "e"]
    write(Path(carried) / ESTIMATES_FILE, gzip.compress(to_csv(estimates, ESTIMATE_FIELDS), mtime=0))


def site_estimates(carried: Path = CARRIED) -> dict[tuple[str, str], tuple[float, float]]:
    """(model, benchmark) -> the estimate the site had at the last carry() and its error; empty before it."""
    path = Path(carried) / ESTIMATES_FILE
    rows = from_csv(gzip.decompress(path.read_bytes())) if path.exists() else []
    return {(r["model_slug"], r["benchmark"]): (float(r["estimate"]), float(r["error"])) for r in rows}


def load(directory: Path = DIR, carried: Path = CARRIED) -> list[dict]:
    """The baseline's rows. Raises SourceError if any part is missing or not as pinned."""
    p = pins()
    rows = verified(_read(Path(directory) / p["file"]), p, p["file"])
    rows = in_order(rows + verified(_read(Path(carried) / CARRIED_FILE), p["carried"], CARRIED_FILE))
    require(hashlib.sha256(_dump(rows)).hexdigest() == p["full_sha256"], "the baseline does not add up")
    return rows


def _read(path: Path) -> bytes:
    require(path.exists(), f"{path} is missing")
    try:
        return gzip.decompress(path.read_bytes())
    except (OSError, EOFError) as e:
        require(False, f"{path}: {e}")


def releases(directory: Path = DIR) -> dict[str, str]:
    """The release dates known of the baseline's models, to check matches with."""
    return {r["model_slug"]: r["release"] for r in from_csv((Path(directory) / "releases.csv").read_bytes())}
