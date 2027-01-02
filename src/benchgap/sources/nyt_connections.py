"""NYT Connections (extended version), by Lech Mazur: the table in the README of his repository.

The repository states no licence: only the facts are taken, a model's name and its score, with a
link to the page.

A model is run at several efforts and its score is its best one. That gave back 91 of the 93
scores the site had on 2026-12-31; of the other two, Claude Sonnet 4.6 and DeepSeek V3.2, the site
had the run without reasoning. Where the site keeps a model's thinking and plain runs apart, the
effort decides which of them it is: aliases/nyt-connections.json has those names with the effort.
"""
from __future__ import annotations

import re

from .http import Client
from .identity import EFFORTS
from .rows import Context, Row, fraction, percentages, require

ID = "nyt-connections"
MIN_ROWS = 80
BENCHMARK = "nyt-connections"
CONTINUES = {BENCHMARK}
BOARDS = {}

URL = "https://raw.githubusercontent.com/lechmazur/nyt-connections/HEAD/README.md"
PAGE = "https://github.com/lechmazur/nyt-connections"
TITLE = "### Leaderboard: Extended Version"      # not 'Newest 100 puzzles', nor the original version's
HEAD = "|Rank|Model|Score %|#Puzzles|"
PUZZLES = 900       # a run on fewer is not the same test: the table had 940 for all
LINE = re.compile(r"\|\d+\|([^|]+)\|(\d+(?:\.\d+)?)\|(\d+)\|")
EFFORT = re.compile(rf"(.+?) \(({EFFORTS}|no)(?: reasoning)?\)")


def fetch(client: Client, context: Context) -> list[Row]:
    answer = client.get(URL, max_bytes=2_000_000)
    context.upstream = answer.etag
    lines = [line.strip() for line in answer.text().splitlines()]
    require(lines.count(TITLE) == 1, f"no table {TITLE!r}, or several")
    lines = lines[lines.index(TITLE) + 1:]
    require(HEAD in lines, "the table does not have the expected columns")
    lines = lines[lines.index(HEAD) + 2:]
    end = next((i for i, line in enumerate(lines) if not line.startswith("|")), len(lines))
    rows = []
    for line in lines[:end]:
        m = LINE.fullmatch(line)
        require(m, f"a line that cannot be read: {line[:80]!r}")
        full, score, puzzles = m[1].strip(), float(m[2]), int(m[3])
        share = fraction(score, full)
        if puzzles < PUZZLES:
            context.drop("not run on all puzzles")
            continue
        effort = EFFORT.fullmatch(full)
        # with its effort if that name is known, else without
        model = effort[1] if effort and context.resolve(full) is None else full
        rows.append(Row(model=model, benchmark=BENCHMARK, score=share, source_url=PAGE,
                        setting=effort[2] if effort else ""))
    return percentages(rows)
