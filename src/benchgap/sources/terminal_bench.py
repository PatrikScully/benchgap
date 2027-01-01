"""Terminal-Bench 4.1, from its owner's repository (Apache-2.0): one JSON file per run.

Every run covers the 66 tasks five times, on the unmodified dataset, and only the
maintainers add runs. The repository has the runs added through it, not all of the
public board (41 files for the 60 scores the site had on 2026-12-31); the 38 scores both
had were the same. The files without a 'leaderboard' are Terminal-Bench 4.0.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from .http import Client
from .identity import EFFORT_RANK, full_name
from .rows import Context, Row, SourceError, require

ID = "terminal-bench"
MIN_ROWS = 30
BENCHMARK = "terminal-bench41"
VERSION = "4-1-0"
CONTINUES = {BENCHMARK}
BOARDS = {}

REPO = "harbor-framework/terminal-bench"
FOLDER = "leaderboard/submissions"
GIT = f"https://github.com/{REPO}"
PAGE = f"https://github.com/{REPO}/blob/main/{FOLDER}"
# newer files have the version after the date: '2026-12-12-4-1-0-openai-gpt-6-3-astra-max-codex.json'
NAMED = re.compile(r"\d{4}-\d\d-\d\d-(\d+-\d+-\d+)-")
OLDER = {"4-0-0"}
MAX_BYTES = 2_000_000   # of one file
MIN_TRIALS = 300        # of 330; its rules ask for all of them


def download(url: str = GIT) -> tuple[str, dict[str, bytes]]:
    """The newest commit and its run files by name, from git: one request for all of them, where GitHub's
    API allows 60 an hour to an address, and GitHub Actions' machines share theirs."""
    with tempfile.TemporaryDirectory() as folder:
        def git(*args: str) -> str:
            return subprocess.run(["git", "-C", folder, *args], check=True, capture_output=True, text=True, timeout=120,
                                  env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}).stdout
        try:
            git("clone", "--quiet", "--depth=1", "--filter=blob:none", "--no-checkout", "--branch=main", url, ".")
            commit = git("rev-parse", "HEAD").strip()
            git("sparse-checkout", "set", "--no-cone", f"/{FOLDER}/*.json")
            git("-c", "core.symlinks=false", "checkout", "--quiet", "main")
        except (OSError, subprocess.SubprocessError) as e:
            raise SourceError(f"{url}: {(getattr(e, 'stderr', None) or str(e)).strip()}") from e
        files = {}
        for path in sorted((Path(folder) / FOLDER).glob("*.json")):
            if re.fullmatch(r"[\w.-]+", path.name):
                require(path.stat().st_size <= MAX_BYTES, f"{path.name}: larger than {MAX_BYTES} bytes")
                files[path.name] = path.read_bytes()
    return commit, files


def fetch(_: Client, context: Context) -> list[Row]:
    context.upstream, files = download()
    rows = []
    for name, data in files.items():
        named = NAMED.match(name)
        version = named[1] if named else ""
        if version not in ("", VERSION):
            other(version, context)
            continue
        try:
            run = json.loads(data)
            version = run.get("leaderboard") or "4-0-0"
            if version != VERSION:
                other(version, context)
                continue
            row = read(run, name)
        except (KeyError, TypeError, ValueError) as e:
            raise SourceError(f"{name}: {type(e).__name__}: {e}") from e
        if row is None:
            context.drop("no score yet, or not on all tasks")
        else:
            rows.append(row)
    return rows


def other(version: str, context: Context) -> None:
    context.drop("another version of the benchmark")
    if version not in OLDER:
        context.review(f"Terminal-Bench {version.replace('-', '.')}", "a new version, so a benchmark of its own: is 4.1 still run?")


def read(run: dict, name: str) -> Row | None:
    about, metrics = run["metadata"], run["metrics"] or {}
    if (metrics.get("n_trials") or 0) < MIN_TRIALS:
        return None
    # the accuracy is a percentage with two decimals: the counts are exact, and show its unit
    score = metrics["successes"] / metrics["n_trials"]
    require(abs(100 * score - metrics["accuracy"]) < 0.01, f"{name}: accuracy {metrics['accuracy']} is not {score:.4f}")
    maker = about["model_org"]["label"]
    label = full_name(about["model_display"]["label"], maker)
    effort = about["reasoning_effort"] or ""
    return Row(
        model=(run["source_filter"] or {}).get("model_name") or label,
        benchmark=BENCHMARK, score=score, source_url=f"{PAGE}/{name}",
        rank=EFFORT_RANK["" if effort == "none" else effort],       # 'none': the agent did not say
        setting=f"{effort}, {about['agent_display']['label']}", run_date=about["date"],
        name=label, release=about.get("release_date") or "", publisher=maker,
    )
