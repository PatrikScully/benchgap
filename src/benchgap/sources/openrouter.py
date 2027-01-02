"""OpenRouter's own benchmark runs, from its public exports (CC BY 4.0), a dated file a day.

It measures each model at every host that serves it, all with the same harness and prompt.
A model's score is the median over its hosts: one host each, so that neither the host
tested most often nor one that serves a broken copy decides. Left out are hosts with less
than nine tenths of the questions, OpenRouter's automatic choice among hosts if there is
another, and models on which the middle half of the hosts is more than 5 pp apart: then
the score is the hosts' setting, not the model. Nothing tells if a single host serves a
broken copy, so its score is held if it is no better than guessing, or far from the model's
other scores on these questions (Ling 3.0 Flash Fin: 16% at one host, where guessing gives
25%). The export does not say at which effort a model ran. It ranks models much like the
site's other GPQA columns do (rank correlation 0.77 with the makers' own numbers, 0.86 to
0.92 with the other three), but with a harness of its own, so it is a board of its own.

Not taken, though in the exports:
- tau2-bench airline: 50 tasks, often run once, so the noise is as large as the differences
  between today's models (rank correlation with the site's other boards: median 0.17);
- the web search runs (BrowseComp, HLE, DeepSearchQA, WideSearch): four models;
- the rankings: how much a model is used.

The export has the last 90 days. A score whose run is older has aged out, it was not
withdrawn: the last one is kept. Once nothing is left in the window, the board is closed.
"""
from __future__ import annotations

import hashlib
import json
import statistics
from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta

from .checks import days
from .http import Client
from .rows import Board, Context, Row, require

ID = "openrouter"
MIN_ROWS = 50
CONTINUES: set[str] = set()
BENCHMARK = "openrouter-gpqa-diamond"
PAGE = "https://openrouter.ai/benchmarks/gpqa-diamond"
BOARDS = {BENCHMARK: Board(
    "GPQA Diamond (OpenRouter)", "knowledge", PAGE,
    "OpenRouter's own run of GPQA Diamond: 198 graduate-level multiple-choice questions in biology, chemistry and"
    " physics, asked at every host that serves the model. The score is the median over the hosts. Random guessing"
    " scores 25%.", "published")}

BASE = "https://openrouter.ai/api/v1/datasets/exports/"
DATASET = "benchmark-leaderboard"
KNOWN = {DATASET, "benchmark-runs", "search-benchmark-lanes", "rankings-daily"}
READ, LEFT_OUT = "gpqa_diamond", {"tau_bench_verified_airline"}
MIN_QUESTIONS = 178         # of 198
MAX_SPREAD = 0.05           # between the quartiles of the hosts' scores
GUESSING = 0.35             # 25%, and three standard errors of 198 questions
SAME_QUESTIONS = ("gpqa-diamond", "gpqa", "vals-gpqa-diamond")      # the site's other scores of GPQA Diamond
FAR = 0.15                  # from the nearest of them: 0.12 is the most on 2027-01-01, for a good score
WINDOW = 90                 # days of runs in an export
MAX_AGE = 7                 # days since the newest export
AUTO = "auto-routing"       # OpenRouter chose the host, a mixture of the others


def fetch(client: Client, context: Context) -> list[Row]:
    lines = export(client, context)
    hosts: dict[str, list[dict]] = defaultdict(list)
    for r in lines:
        if r["benchmark"] == READ:
            # the version's id only if the model is not listed any more: it has a date in it
            hosts[r["model_slug"] or r["model_permaslug"]].append(r)
        elif r["benchmark"] in LEFT_OUT:
            context.drop("tau2-bench airline: too noisy")
        else:
            context.review(f"OpenRouter's benchmark {r['benchmark']}", "new in its exports")
    rows = [alone(row, context) for model, runs in sorted(hosts.items()) if (row := score(model, runs, context))]

    start = (date.fromisoformat(context.today) - timedelta(days=WINDOW)).isoformat()
    aged = [r for r in context.last_good if r.model not in hosts and r.run_date <= start]
    if not rows and aged:
        context.close(BENCHMARK, f"no run for {WINDOW} days")
    return rows + aged


def alone(row: Row, context: Context) -> Row:
    """Hold the score of a single host if it may be the host's fault."""
    if row.setting.startswith("median of "):
        return row
    slug = context.resolve(row.model)
    others = [context.baseline[slug, b] for b in SAME_QUESTIONS if (slug, b) in context.baseline]
    if row.score <= GUESSING:
        return replace(row, held="one host only, and no better than guessing: a broken copy?")
    if others and min(abs(row.score - x) for x in others) > FAR:
        return replace(row, held="one host only, and far from the model's other scores: a broken copy?")
    return row


def export(client: Client, context: Context) -> list[dict]:
    """The rows of the newest dated file, which is checked against its manifest."""
    index = client.get(BASE + "index.json", max_bytes=1_000_000).json()
    sets = {d["id"]: d for d in index["datasets"]}
    require(index["license"]["name"] == "CC BY 4.0", f"the licence is {index['license']['name']} now")
    require(DATASET in sets, f"no {DATASET} in the exports")
    for new in sorted(sets.keys() - KNOWN):
        context.review(f"OpenRouter's export {new}", "a new one")

    manifest = client.get(ours(sets[DATASET]["latest_manifest_url"]), max_bytes=1_000_000).json()
    day, file = manifest["snapshot_date"], manifest["files"]["json"]
    require(manifest["schema_version"] == "v1", f"schema {manifest['schema_version']}")
    require(days(day, context.today) <= MAX_AGE, f"the newest export is of {day}")
    body = client.get(ours(file["url"]), max_bytes=20_000_000).body
    require(hashlib.sha256(body).hexdigest() == file["sha256"], f"{file['url']}: not the checksum of its manifest")
    data = json.loads(body)
    require(data["license"]["name"] == "CC BY 4.0", f"the licence is {data['license']['name']} now")
    require(len(data["rows"]) == manifest["row_count"], f"{len(data['rows'])} rows, the manifest says {manifest['row_count']}")
    context.upstream = day
    return data["rows"]


def ours(url: str) -> str:
    require(url.startswith(BASE), f"{url} is not one of the exports")
    return url


def score(model: str, runs: list[dict], context: Context) -> Row | None:
    for r in runs:
        require(0 <= r["accuracy"] <= 1, f"{model} at {r['provider_name']}: {r['accuracy']}")
    full = [r for r in runs if r["total_questions"] >= MIN_QUESTIONS]
    used = [r for r in full if r["provider_name"] != AUTO] or full
    if not used:
        context.drop("not run on all questions")
        return None
    values = [r["accuracy"] for r in used]
    if len(values) > 1:
        low, _, high = statistics.quantiles(values, n=4, method="inclusive")
        if high - low > MAX_SPREAD:
            context.drop("the hosts disagree on it")
            return None
    maker, _, name = (used[0]["model_name"] or "").rpartition(": ")     # 'Anthropic: Claude Fable 5.2'
    return Row(
        model=model, benchmark=BENCHMARK, score=statistics.median(values), source_url=PAGE,
        setting=f"median of {len(used)} hosts" if len(used) > 1 else used[0]["provider_name"],
        run_date=max(r["last_run_timestamp"] for r in runs)[:10],
        name=name.strip(), publisher=maker,
    )
