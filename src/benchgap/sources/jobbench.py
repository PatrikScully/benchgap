"""JobBench, by its authors: the two result files of its website. 65 tasks from 35 office occupations.

The website's repository is under Apache-2.0, these files with it; nothing is said of the scores alone.

leaderboard.json is the table on the page: every model in OpenCode, at its highest effort, judged by
Grok 4.3. leaderboard-codex.json has earlier runs, most of them in the maker's own harness (Claude
Code, Codex CLI); the page does not show it as a table. Of the site's 23 scores on 2026-12-31 that can
be compared, 20 were the same within 1 pp with the second file first and the first one for all other
models, so that is the order here too. A model in both had up to 7.7 points more in its maker's harness.
The other three: GPT-5.5 and Claude Opus 4.7 (1.8 and 1.4 points less on the site), and Kimi K3, which
the authors have corrected.
"""
from __future__ import annotations

from .http import Client
from .rows import Context, Row, fraction, require

ID = "jobbench"
MIN_ROWS = 30
BENCHMARK = "jobbench"
CONTINUES = {BENCHMARK}
BOARDS = {}

FILES = "https://raw.githubusercontent.com/Job-Bench/job-bench.github.io/HEAD/src/data/"
# file -> the page that shows it; the later one comes first
PAGES = {
    "leaderboard.json": "https://job-bench.github.io/",
    "leaderboard-codex.json": "https://github.com/Job-Bench/job-bench.github.io/blob/HEAD/src/data/leaderboard-codex.json",
}
TASKS = 65
MIN_TASKS = 60      # a run on fewer is not the whole test: the lowest had 61
POINTS = 3.0        # the score is not exactly points / possible points, but was within 1.8 of it


def fetch(client: Client, context: Context) -> list[Row]:
    rows, tags = [], []
    for rank, (name, page) in enumerate(PAGES.items()):
        answer = client.get(FILES + name, max_bytes=5_000_000)
        tags.append(answer.etag)
        data = answer.json()
        runs = data["leaderboard"]
        require(data["totalTasks"] == TASKS, f"{name}: {data['totalTasks']} tasks, not {TASKS}: another version of the benchmark")
        require(len(runs) == data["totalModels"], f"{name}: {len(runs)} models, not {data['totalModels']}")
        require(any(r["overallScore"] > 1 for r in runs), f"{name}: the scores are fractions now, not percentages")
        for r in runs:
            model, score = r["displayName"], r["overallScore"]
            points, most = r.get("totalScore", 0), r.get("maxScore", 0)
            share = fraction(score, model)
            if r.get("tasksEvaluated", TASKS) < MIN_TASKS:      # the newest do not say
                context.drop("not run on all tasks")
                continue
            require(not most or abs(score - 100 * points / most) < POINTS,
                    f"{model}: {score} is not {points} of {most} points")
            rows.append(Row(model=model, benchmark=BENCHMARK, score=share, source_url=page,
                            rank=rank, setting=r["framework"] or "harness not stated", publisher=r["family"]))
    context.upstream = " ".join(tags)
    return rows
