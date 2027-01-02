"""DeepSWE, by Datacurve: the data file of its leaderboard, version 1.1 of the benchmark.

The file states no licence (the tasks are Apache-2.0, a copy of the older board on Hugging Face
says CC BY 4.0): only the facts are taken, a model's name, its effort and its score, with a link.

Every model runs in the same harness, mini-SWE-agent, four times on the 113 tasks. The score is
the share of attempts that solved their task, and of a model's efforts the best. On 2026-12-31 the
site's column was a mix: this board's scores, older ones of it, and what makers report of their own
models. Here the owner's run comes first; for models it does not have, the others stay.
"""
from __future__ import annotations

from .http import Client
from .rows import Context, Row, require

ID = "deepswe"
MIN_ROWS = 20
BENCHMARK = "deepswe"
CONTINUES = {BENCHMARK}
BOARDS = {}

URL = "https://deepswe.datacurve.ai/artifacts/v1.1/leaderboard-live.json"
PAGE = "https://deepswe.datacurve.ai/"
TASKS = 113
HARNESS = "mini-swe-agent"
MIN_ATTEMPTS = 3 * TASKS    # of four runs; errors of a provider do not count as attempts


def fetch(client: Client, context: Context) -> list[Row]:
    answer = client.get(URL, max_bytes=20_000_000)
    context.upstream = answer.etag
    data = answer.json()
    require(data["n_tasks_in_set"] == TASKS, f"{data['n_tasks_in_set']} tasks, not {TASKS}: another version of the benchmark")
    rows = []
    for r in data["rows"]:
        what, n, passed = r["config"], r["n_attempted"], r["n_passed"]
        if r["harness"] != HARNESS:
            context.drop("in another harness")
            continue
        if n < MIN_ATTEMPTS:
            context.drop("not run often enough yet")
            continue
        require(0 <= passed <= n and abs(r["pass_rate"] - passed / n) < 1e-3, f"{what}: {r['pass_rate']} is not {passed} of {n}")
        rows.append(Row(model=r["model"], benchmark=BENCHMARK, score=round(passed / n, 6), source_url=PAGE,
                        setting=f"{r['reasoning_effort'] or 'effort not stated'}, {HARNESS}", publisher=r.get("provider") or ""))
    return rows
