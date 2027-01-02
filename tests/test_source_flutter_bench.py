"""Flutter Bench: offline, on a small made-up page."""
import json

import pytest

from benchgap.sources import flutter_bench
from benchgap.sources.rows import SourceError, best
from test_source_owners import run


def one(model="GPT-7", passed=7, effort="max", tasks=14, variant="baseline", **metrics):
    return {"model": model, "modelProvider": "openai", "agent": "codex 1.0", "reasoningEffort": effort, "variant": variant,
            "completedAt": "2026-12-07T22:55:17-08:00", "tasks": [{"metrics": {"passedAnyTrial": i < passed}} for i in range(tasks)],
            "metrics": {"totalTasks": tasks, "passAtKTaskCount": passed, "passAtKRate": round(passed / tasks, 4), **metrics}}


def page(*runs, schema="1", status="complete", trials=5):
    data = {"rawResultsJson": {"schemaVersion": schema, "snapshot": {
        "id": "baseline-2026-12-11", "status": status, "trialsPerTask": trials, "scoring": {"passThreshold": 1.0}}, "runs": runs}}
    return f"<html><!--@interactive data<{json.dumps(data, separators=(',', ':'))}>--><p>Leaderboard</p></html>".encode()


def test_flutter_bench():
    rows, context, asked = run(flutter_bench, page(
        one(), one(passed=9, effort="high"), one("GPT-6", 4, None), one("GPT-6", 14, variant="with skills")))
    gpt6, gpt7 = best(rows)
    assert (gpt7.score, gpt7.setting, gpt7.run_date) == (0.5, "max, codex 1.0", "2026-12-07")   # the highest effort, not the highest score
    assert (gpt6.score, gpt6.setting) == (round(4 / 14, 6), "effort not stated, codex 1.0")
    assert context.dropped == {"not the plain agent": 1} and context.upstream == "baseline-2026-12-11"
    assert asked == [flutter_bench.URL]


@pytest.mark.parametrize("body, why", [
    (b"<html></html>", "does not have its data"),
    (page(one()) * 2, "twice"),
    (b'<!--{"rawResultsJson":{"runs":', "flutterbench: "),
    (page(one(), schema="2"), "schema 2"),
    (page(one(), status="running"), "status running"),
    (page(one(), trials=3), "another measure"),
    (page(one(tasks=15)), "another version"),
    (page(one(effort="ultra")), "ultra"),
    (page(one(passAtKRate=50.0)), "50.0 is not 7 of 14"),
])
def test_flutter_bench_failures(body, why):
    with pytest.raises(SourceError, match=why):
        run(flutter_bench, body)
