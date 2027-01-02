"""AutoRLBench, by Thinking-Space: the data file of its leaderboard (Apache-2.0, the repository's licence).

Training runs of reinforcement learning that went wrong: an agent has to find the cause (issue) and,
where there is a repaired run, to fix it (solution). The score is the owner's Overall, the mean of
the two, each the mean over its tasks of up to three rounds.

The owner still adds, corrects and removes tasks every few days and then scores every model again,
so a score moves without a new model: GPT-6.2 Astra had 0.19 on 51 tasks and 0.24 on 74 a week later.
So the file is always taken as a whole: in it all models are on the same tasks, as it states them.
"""
from __future__ import annotations

from .http import Client
from .rows import Board, Context, Row, require

ID = "autorlbench"
MIN_ROWS = 16
BENCHMARK = "autorlbench"
CONTINUES = set()

URL = "https://raw.githubusercontent.com/Thinking-Space/AutoRLBench/HEAD/page/latest-results.json"
PAGE = "https://thinking-space.github.io/AutoRLBench/"
BOARDS = {BENCHMARK: Board(
    "AutoRLBench", "coding", PAGE,
    "Reinforcement learning training runs that went wrong: an agent has to find the root cause and, where a repaired"
    " run exists, fix the code. Each model runs in one coding agent, mostly its maker's. The task list still changes.",
    "published")}
# how it is scored: with any other, the scores are of another benchmark
SCORED = {"protocol": "autorlbench-issue-v2-strict-20261206", "score_metric": "strict_pass", "judge_model": "gpt-5.6-terra"}
ROUNDS = "Issue = avg@3 "       # on 2026-12-18 it was still another rule, under the same protocol
LEVELS = ("issue", "solution")
MIN_TASKS = {"issue": 50, "solution": 15}   # there were 74 and 26
COVERED = 0.9       # a model on a smaller share of the tasks is not comparable yet


def fetch(client: Client, context: Context) -> list[Row]:
    answer = client.get(URL, max_bytes=10_000_000)
    context.upstream = answer.etag
    data = answer.json()
    about = data["metadata"]
    for k, v in SCORED.items():
        require(about[k] == v, f"{k} is {about[k]!r}, not {v!r}: another version of the benchmark")
    require(about["scoring"].startswith(ROUNDS), f"scored in another way: {about['scoring'][:80]!r}")
    tasks = {k: about[f"{k}_tasks"] for k in LEVELS}
    require(all(tasks[k] >= MIN_TASKS[k] for k in LEVELS), f"only {tasks} tasks")
    rows = []
    for r in data["leaderboard"]:
        model, score = r["model"], r["overall"]
        require(all(0 <= r[k] <= 1 for k in (*LEVELS, "overall")), f"{model}: not fractions")
        require(abs(score - (r["issue"] + r["solution"]) / 2) < 1e-6, f"{model}: {score} is not the mean of its two parts")
        if any(r[f"{k}_tasks"] < COVERED * tasks[k] for k in LEVELS):
            context.drop("not run on all tasks yet")
            continue
        rows.append(Row(model=model, benchmark=BENCHMARK, score=round(score, 6), source_url=PAGE,
                        setting=f"{r['agent']}, {r['issue_tasks']} issue and {r['solution_tasks']} solution tasks"))
    return rows
