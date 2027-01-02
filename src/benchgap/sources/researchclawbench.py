"""ResearchClawBench, by InternScience: the data file of its leaderboard (MIT, the repository's licence).

Of its entries only those in ResearchHarness are models: the owner's own light harness, the same
for all. The others are agent products and not read. The score is the mean over the tasks with a
score, as on the page: some models have a few tasks without one. This gave back all 19 scores the
site had on 2026-12-31.
"""
from __future__ import annotations

import re

from .http import Client
from .rows import Context, Row, fraction, percentages, real_date, require

ID = "researchclawbench"
MIN_ROWS = 18
BENCHMARK = "researchclawbench"
CONTINUES = {BENCHMARK}
BOARDS = {}

URL = "https://raw.githubusercontent.com/InternScience/ResearchClawBench-Home/HEAD/data/leaderboard.json"
PAGE = "https://internscience.github.io/ResearchClawBench-Home/"
TASKS = 40
MIN_TASKS = 30      # with a score; the least was 33
AGENT = re.compile(r"ResearchHarness \((.+)\)")
DAY = re.compile(r"_(20\d\d)(\d\d)(\d\d)_")     # in a run's id


def fetch(client: Client, context: Context) -> list[Row]:
    answer = client.get(URL, max_bytes=10_000_000)
    context.upstream = answer.etag
    data = answer.json()
    tasks = set(data["tasks"])
    require(len(tasks) == TASKS, f"{len(tasks)} tasks, not {TASKS}: another version of the benchmark")
    rows = []
    for agent, runs in data["scores"].items():
        m = AGENT.fullmatch(agent)
        if not m:
            context.drop("an agent product, not a model")
            continue
        model = m[1]
        require(runs.keys() <= tasks, f"{agent}: tasks that are not in the list")
        require(all(r["model_display"] == model for r in runs.values()), f"{agent}: runs of another model")
        scores = [r["score"] for r in runs.values() if r["score"] is not None]
        require(all(0 <= s <= 100 for s in scores), f"{agent}: a score that is not in 0 to 100")
        if len(scores) < MIN_TASKS:
            context.drop("too few tasks with a score")
            continue
        days = ["-".join(d.groups()) for r in runs.values() if (d := DAY.search(r["run_id"]))]
        rows.append(Row(model=model, benchmark=BENCHMARK, score=fraction(sum(scores) / len(scores), agent), source_url=PAGE,
                        setting=f"ResearchHarness, {len(scores)} of {TASKS} tasks", run_date=real_date(max(days, default=""))))
    return percentages(rows)
