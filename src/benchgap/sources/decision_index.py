"""The Jev Decision Index (https://huggingface.co/spaces/multimodalart/jev-decision-index, CC BY 4.0): small
models that read a state and a question and return a decision. One JSON file, updated every week or two.

The site's six columns are one edition of it, EDITION. Another edition is another measurement: from 0.3.1
to 0.4.1 every score changed, by up to 9 points; within 0.4.1 three of 195 did in ten weeks, by about 1. On
2026-12-31 the file gave all 654 scores the site had. So a new edition closes the six columns, and its full
score becomes a benchmark of its own.

Most of its systems are small experiments that the site does not have. Those it had on the first fetch are
not rows but the catalogue: one that a second source measures as well becomes a model of the site, and has its
scores from then on. One that was added later is new: its rows go to the rules for new models (Identity.create),
which need the name of its maker, and it waits in the report if they refuse it.

Never read: "references", other people's scores of general models.
"""
from __future__ import annotations

import re

from .http import Client
from .rows import Board, Context, Known, Row, SourceError, require

ID = "decision-index"
PAGE = "https://huggingface.co/spaces/multimodalart/jev-decision-index"
URL = f"{PAGE}/raw/main/data/index.json"
CARD = "https://huggingface.co/datasets/multimodalart/decision-index-leaderboard/raw/main/README.md"
MIN_ROWS = 500

LABEL = "Decision Index 0.4.1"
EDITION = (LABEL, "release-v4", "b2b56d6fb636837ca469e689087bdbf373dda8de7638aa2da6793e6eda0792d5")    # and its tests
FULL = "decisionindex"
AREAS = {
    "arts": "jev-decision-index-03-arts",
    "knowledge": "jev-decision-index-03-knowledge",
    "language": "jev-decision-index-03-language",
    "tools": "jev-decision-index-03-tools",
    "retrieval": "jevdecisionindex03retrieval",
}
CONTINUES = {FULL, *AREAS.values()}
BOARDS: dict[str, Board] = {}

MAX_PENDING = 0.01      # of its requests still to be run again: more, and a system new to the site waits
SAME = 0.01             # a score further than this from the frozen one has changed;
MAX_CHANGED = 0.05      # ... if more than this share did, it is another edition, whatever its label says
# ways to use a general model ('gpt-6-luna' in a decision mode): not that model's own score
SERVED = {"inference technique", "hosted API"}


def edition(suite: dict, context: Context) -> tuple[str, dict[str, str]]:
    """The benchmarks that this edition's full score and areas belong to."""
    require(suite["headline"] == "balanced_skill", f"its headline score is now {suite['headline']!r}")
    now = (suite["label"], suite["edition"], suite["corpus_sha256"])
    if now == EDITION:
        return FULL, AREAS
    label = suite["label"]
    require(re.fullmatch(r"Decision Index \d+(\.\d+)+", label) and label != LABEL, f"{label} with other tests, or not an edition: {now}")
    name = re.sub(r"[ .]", "-", label.lower())
    context.boards[name] = Board(
        label, "general", PAGE,
        f"Full score of {label}: decisions on private test sets, of the same skills as its public suite and of new domains."
        " Scores of two editions are not comparable.", "published")
    return name, {}


def fetch(client: Client, context: Context) -> list[Row]:
    card = client.get(CARD, max_bytes=1_000_000).text()
    require(re.search(r"^license: cc-by-4\.0$", card, re.M), f"{CARD}: no longer says CC BY 4.0")
    answer = client.get(URL, max_bytes=40_000_000)
    try:
        doc = answer.json()
        full, areas = edition(doc["suite"], context)
        systems = [*doc["models"], doc["jev"]]
        rows = [r for s in systems for r in scores(s, full, areas, context)]
        require(max(s["v03"]["v"] for s in systems) > 1, "the full scores are not percentages")
    except (ValueError, KeyError, TypeError) as e:
        raise SourceError(f"{URL}: not as expected: {type(e).__name__}: {e}") from e
    context.upstream = f"{doc['suite']['label']}, {doc['generated_utc'][:10]}"

    for old in sorted((CONTINUES | {r.benchmark for r in context.last_good}) - {full, *areas.values()}):
        context.close(old, f"superseded by {doc['suite']['label']}")
    same_edition(rows, context)
    gone = {slug for slug, b in context.baseline if b == FULL} - {context.resolve(r.model) for r in rows}
    if gone:
        context.review(f"{len(gone)} of the site's systems are no longer in the index", f"withdrawn or renamed: {', '.join(sorted(gone))}")
    return rows


def scores(system: dict, full: str, areas: dict[str, str], context: Context) -> list[Row]:
    """A system's scores, if the site has it; if not, it goes into the catalogue."""
    name = system.get("version") or system["engine"]
    if name.startswith("jev-") and context.resolve(name) is None:
        name = name.removesuffix(".0")      # the site has Jev 1.13.0, but 1.14 and 1.16
    slug = context.resolve(name)
    if (slug, FULL) not in context.baseline:
        if system["pending"] > MAX_PENDING:
            context.drop("a new system with runs still pending")
            return []
        served = system["meta"].get("kind") in SERVED and not name.startswith("jev-")
        if slug is None and (served or not context.last_good or name in {m.model for m in context.last_models}):
            context.drop("a system the site does not have")
            context.models.append(Known(name, system["name"]))
            return []
        if slug is not None and served:
            context.review(name, f"{slug} itself, or a way to use it ({system['meta']['kind']})?")
            return []
    found = {full: percent(system["v03"]["v"], name)}
    combined = {c["id"]: c["combined"] for c in system["categories"]}
    for area, benchmark in areas.items():
        require(0 <= combined[area] <= 1, f"{name}: {area} is {combined[area]}")
        found[benchmark] = combined[area]
    maker = "" if slug else (system["meta"].get("org") or {}).get("name") or ""     # asked of a new model only
    return [Row(model=name, benchmark=b, score=v, source_url=PAGE, name=system["name"], publisher=maker) for b, v in found.items()]


def percent(value: float, name: str) -> float:
    require(0 <= value <= 100, f"{name} has {value}")
    return round(value / 100, 6)


def same_edition(rows: list[Row], context: Context) -> None:
    """The label is checked already; so are the scores: they go into one column with the frozen ones."""
    was = [(r.score, context.baseline[k]) for r in rows if (k := (context.resolve(r.model), r.benchmark)) in context.baseline]
    changed = sum(abs(a - b) > SAME for a, b in was)
    require(changed <= MAX_CHANGED * len(was), f"{changed} of {len(was)} scores differ from the frozen ones of {LABEL}: another edition?")
