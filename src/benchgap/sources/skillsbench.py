"""SkillsBench v1.1, from BenchFlow's repository (Apache-2.0): the data file of its website.

The score is the share of the 87 tasks solved with Skills, and of a model run in several
harnesses the best one: that gives back all 21 scores the site had on 2026-12-31. The
file is TypeScript, but the entries read here have one plain form; if only some of them
can be read, none are taken.
"""
from __future__ import annotations

import re

from .http import Client
from .identity import full_name
from .rows import Context, Row, require

ID = "skillsbench"
MIN_ROWS = 20
BENCHMARK = "skillsbench"
CONTINUES = {BENCHMARK}
BOARDS = {}

FILE = "benchflow-ai/skillsbench/{}main/website/src/data/benchmark-extras.ts"
URL = "https://raw.githubusercontent.com/" + FILE.format("")
PAGE = "https://github.com/" + FILE.format("blob/")
CONDITION = r"\{ rate: ([\d.]+), ci: [\d.]+, minutes: [\d.]+ \}"
ENTRY = re.compile(
    r'"([^"|]+)\|([^"]+)": \{\s*configId: "[^"]+",\s*family: "([^"]+)",\s*'
    rf"(?:no: {CONDITION},\s*)?withSkills: {CONDITION}"
)


def fetch(client: Client, context: Context) -> list[Row]:
    answer = client.get(URL, max_bytes=2_000_000)
    context.upstream = answer.etag
    text = answer.text()
    require("v1.1 snapshot" in text and "87x3 denominator" in text, "not the 87 tasks of version 1.1 any more")
    entries = ENTRY.findall(text)
    n = len(re.findall(r'\bconfigId: "', text))
    require(entries and len(entries) == n, f"only {len(entries)} of {n} entries can be read")
    rows = []
    for harness, model, family, _, rate in entries:
        require(0 <= float(rate) <= 100, f"{model}: {rate} is not a percentage")
        model = full_name(model, family)
        rows.append(Row(model=model, benchmark=BENCHMARK, score=float(rate) / 100, source_url=PAGE, setting=harness,
                        name=model, publisher=family))
    require(any(r.score > 0.01 for r in rows), "the rates are fractions now, not percentages")
    return rows
