"""Each source's last good rows, kept between runs.

A directory (default data/sources) the daily job carries from one run to the next:

- manifest.json: what is known of each source (Store.about) and of the last load
- <id>.csv: its last good rows; <id>.models.csv: its catalogue of models, if it has one
- seen.csv: when each source first had a model
- models.csv: the models the site got from the sources (identity.py)
- live.csv: the scores on the site that are not of the baseline; next.csv: those of the next load
- changes/<date>.csv: what each load changed

It holds only data the sources allow to be shared, so it can be committed: nothing of
the baseline, and with that nothing of Artificial Analysis (baseline.py).
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
from dataclasses import asdict, fields
from pathlib import Path

from .rows import Known, Row, SourceError, require

FIELDS = [f.name for f in fields(Row)]
KNOWN_FIELDS = [f.name for f in fields(Known)]
MODEL_FIELDS = ["slug", "name", "release", "release_basis", "source", "created"]
SEEN_FIELDS = ["source", "key", "first_seen"]
LIVE_FIELDS = ["model_slug", "benchmark", "score", "data_source", "tier"]
CHANGE_FIELDS = ["date", "change", "model", "benchmark", "before", "after", "source"]


def to_csv(rows: list[dict], columns: list[str], newline: str = "\n") -> bytes:
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=columns, lineterminator=newline)
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue().encode("utf-8")


def from_csv(data: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline="")))


def write(path: Path, data: bytes) -> None:
    """Replace a file in one step: a run cut off leaves the old one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


class Store:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        path = self.root / "manifest.json"
        self.manifest = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"sources": {}}

    def about(self, sid: str) -> dict:
        """What is known of a source: fetched (its last good fetch), changed (the last one that
        differed), rows, sha256, upstream, boards, closed, failed, dropped, reviews, warnings, error."""
        return self.manifest["sources"].setdefault(sid, {})

    def save(self) -> None:
        write(self.root / "manifest.json",
              (json.dumps(self.manifest, indent=1, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8", "replace"))

    def rows(self, sid: str) -> list[Row]:
        """A source's last good rows; none before its first good run."""
        about = self.about(sid)
        if "sha256" not in about:
            return []
        try:
            data = (self.root / f"{sid}.csv").read_bytes()
        except FileNotFoundError:
            raise SourceError("its last good rows are missing") from None
        require(hashlib.sha256(data).hexdigest() == about["sha256"], "its last good rows do not match the manifest")
        return [Row(**{**r, "score": float(r["score"]), "rank": float(r["rank"])}) for r in from_csv(data)]

    def keep(self, sid: str, rows: list[Row], models: list[Known], about: dict) -> None:
        """Make these a source's last good rows."""
        data = to_csv([{**asdict(r), "score": f"{r.score:.6f}", "rank": repr(float(r.rank))} for r in rows], FIELDS)
        write(self.root / f"{sid}.csv", data)
        if models:
            write(self.root / f"{sid}.models.csv", to_csv([asdict(m) for m in models], KNOWN_FIELDS))
        self.manifest["sources"][sid] = {**about, "rows": len(rows), "sha256": hashlib.sha256(data).hexdigest()}
        self.save()

    def known(self, sid: str) -> list[Known]:
        """A source's catalogue of models."""
        return [Known(**r) for r in self.table(f"{sid}.models.csv")]

    def seen(self) -> dict[tuple[str, str], str]:
        """(source, model key) -> the day the source first had the model; '' for those of its first run."""
        return {(r["source"], r["key"]): r["first_seen"] for r in self.table("seen.csv")}

    def keep_seen(self, seen: dict[tuple[str, str], str]) -> None:
        self.keep_table("seen.csv", [dict(zip(SEEN_FIELDS, (*k, day))) for k, day in sorted(seen.items())], SEEN_FIELDS)

    def table(self, name: str) -> list[dict]:
        """One of the other files; empty before it is first written."""
        path = self.root / name
        return from_csv(path.read_bytes()) if path.exists() else []

    def keep_table(self, name: str, rows: list[dict], columns: list[str]) -> None:
        write(self.root / name, to_csv(rows, columns))
