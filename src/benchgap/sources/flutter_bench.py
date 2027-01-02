"""Flutter Bench, by the Flutter team at Google: the data inside its leaderboard page
(https://flutter.dev/flutterbench, CC BY 4.0).

The score is Pass@5, the column the page sorts by: the share of the 14 tasks that at least one of
five trials solved. A model is run at one or two efforts and its score is the one at the highest,
which gave back all 12 scores the site had on 2026-12-31. Each maker's models run in its own
agent: Claude Code, Codex or Antigravity CLI.
"""
from __future__ import annotations

import json

from .http import Client
from .identity import EFFORT_RANK
from .rows import Context, Row, SourceError, require

ID = "flutter-bench"
MIN_ROWS = 10
BENCHMARK = "flutter-bench"
CONTINUES = {BENCHMARK}
BOARDS = {}

URL = "https://flutter.dev/flutterbench"
START = '{"rawResultsJson":'     # the data stands in a comment of the page
TASKS = 14
TRIALS = 5


def fetch(client: Client, context: Context) -> list[Row]:
    page = client.get(URL, max_bytes=10_000_000).text()
    require(page.count(START) == 1, "the page does not have its data, or has it twice")
    try:
        data = json.JSONDecoder().raw_decode(page, page.index(START))[0]["rawResultsJson"]
    except json.JSONDecodeError as e:
        raise SourceError(f"{URL}: {e}") from e
    about = data["snapshot"]
    context.upstream = about["id"]
    require(data["schemaVersion"] == "1" and about["status"] == "complete",
            f"schema {data['schemaVersion']}, status {about['status']}")
    require(about["trialsPerTask"] == TRIALS and about["scoring"]["passThreshold"] == 1,
            f"{about['trialsPerTask']} trials, passed at {about['scoring']['passThreshold']}: another measure")
    rows = []
    for r in data["runs"]:
        model, effort, m = r["model"], r["reasoningEffort"] or "", r["metrics"]
        if r["variant"] != "baseline":
            context.drop("not the plain agent")
            continue
        require(m["totalTasks"] == len(r["tasks"]) == TASKS, f"{model}: {m['totalTasks']} tasks, not {TASKS}: another version")
        require(effort in EFFORT_RANK, f"{model}: an unknown effort {effort!r}")
        passed = sum(t["metrics"]["passedAnyTrial"] for t in r["tasks"])
        require(passed == m["passAtKTaskCount"] and abs(m["passAtKRate"] - passed / TASKS) < 1e-3,
                f"{model}: {m['passAtKRate']} is not {passed} of {TASKS}")
        rows.append(Row(model=model, benchmark=BENCHMARK, score=round(passed / TASKS, 6), source_url=URL,
                        rank=EFFORT_RANK[effort], setting=f"{effort or 'effort not stated'}, {r['agent']}",
                        run_date=r["completedAt"][:10], publisher=r["modelProvider"]))
    return rows
