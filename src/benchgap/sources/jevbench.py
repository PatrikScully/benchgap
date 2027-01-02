"""JevBench, by Benchmark Heaven (https://benchmarkheaven.com/jev-models): models that read a state and a question
and return a typed decision. One JSON file, the feed of its live board, updated almost daily.

The page declares the JevBench dataset under the MIT licence of its repository. The feed has only its
own measurements; the site's other endpoints mix in Artificial Analysis's numbers, and are never read.

The score is its headline, Capability: the mean of Intelligence (accuracy, corrected for chance) and
Calibration. Not the Composite, which moves with price and speed, and which the site's JevBench 1.4 and
1.5 are: so this is a board of its own. A model is known by its key, as the names change.

Most of its systems are small experiments that the site does not have: they are not rows but the
catalogue. One that becomes a model of the site has its score from then on.
"""
from __future__ import annotations

import re

from .http import Client
from .rows import Board, Context, Known, Row, SourceError, fraction, percentages, reason, require

ID = "jevbench"
URL = "https://benchmarkheaven.com/api/jevbench/latest"
PAGE = "https://benchmarkheaven.com/jev-models"
MIN_ROWS = 90
BENCHMARK = "jev-bench17"
CONTINUES: set[str] = set()
BOARDS = {BENCHMARK: Board(
    "JevBench 1.7 Capability", "general", PAGE,
    "Mean of two scores on public and sealed decision tasks: accuracy, corrected for chance, and calibration, how well the"
    " stated probabilities hold. A decision that takes over 10 seconds counts as wrong. Run by Benchmark Heaven.", "published")}

SCHEMA = 2
METHOD = "v1.7"         # another method is another measurement: a board of its own
MIN_SYSTEMS = 500       # it had 683
ROUNDING = 0.02         # some rows are rounded to two decimals


def fetch(client: Client, context: Context) -> list[Row]:
    answer = client.get(URL, max_bytes=20_000_000)
    try:
        doc = answer.json()
        require(doc["schema_version"] == SCHEMA and doc["benchmark"] == "JevBench", "another layout, or not JevBench")
        require(doc["method"]["label"] == METHOD, f"method {doc['method']['label']}, not {METHOD}: another measurement")
        require(doc["headline"] == "capability", f"its headline score is now {doc['headline']!r}")
        systems = doc["systems"]
        require(len(systems) >= MIN_SYSTEMS, f"only {len(systems)} systems")
        rows = [r for s in systems if (r := row(s, context))]
    except (ValueError, KeyError, TypeError) as e:
        raise SourceError(f"{URL}: not as expected: {reason(e)}") from e
    context.upstream = doc["revision"]
    return percentages(rows)


def row(system: dict, context: Context) -> Row | None:
    """A system's score, if it is ranked and the site has the model."""
    key, name = system["key"], system["name"]
    if system["listing"] != "ranked":       # no price, a part of the tasks only, or another system inside
        context.drop("not ranked")
        return None
    if system["method"] not in (METHOD, None):      # None: measured since December, under the same rule
        context.drop("still scored by an older method")
        return None
    score, axes = system["capability"]["score"], system["axes"]
    share = fraction(score, name)
    mean = (axes["intelligence"] + axes["calibration"]) / 2
    require(abs(score - mean) <= ROUNDING, f"{name}: {score} is not the mean of Intelligence and Calibration, {mean}")
    if context.resolve(key) is None:
        context.drop("a system the site does not have")
        context.models.append(Known(key, re.sub(r" \(.*", "", name)))
        return None
    return Row(model=key, benchmark=BENCHMARK, score=share, source_url=PAGE, name=name,
               run_date=(system["draw"] or {}).get("measured_on") or "")
