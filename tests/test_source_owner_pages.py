"""NYT Connections and DeepSWE: offline, on small made-up files."""
import pytest

from benchgap.sources import deepswe, nyt_connections
from benchgap.sources.rows import SourceError
from test_source_owners import run

TABLE = """# NYT Connections
### Leaderboard: Extended Version
|Rank|Model|Score %|#Puzzles|
|----|-----|------:|-------:|
{}

### Leaderboard: Newest 100 Puzzles
|Rank|Model|Score %|#Puzzles|
|----|-----|------:|-------:|
|1|GPT-7 (max)|12.0|100|
"""


def nyt(*lines, **context):
    rows, context, asked = run(nyt_connections, TABLE.format("\n".join(lines)).encode(), **context)
    assert asked == [nyt_connections.URL]
    return rows, context


def test_nyt_connections():
    rows, context = nyt("|1|GPT-7 (max)|98.3|940|", "|2|GPT-7 (low reasoning)|71|940|", "|3|Qwen 9|50.5|940|", "|4|Tiny 1|9.1|80|")
    assert [(r.model, r.score, r.setting) for r in rows] == [("GPT-7", 0.983, "max"), ("GPT-7", 0.71, "low"), ("Qwen 9", 0.505, "")]
    assert context.dropped == {"not run on all puzzles": 1}


def test_nyt_connections_keeps_an_effort_that_is_a_model_of_its_own():
    rows, _ = nyt("|1|GPT-7 (max)|98.3|940|", "|2|GPT-7 (no reasoning)|71|940|", resolve=lambda name: "gpt-7-plain" if name == "GPT-7 (no reasoning)" else None)
    assert [r.model for r in rows] == ["GPT-7", "GPT-7 (no reasoning)"]


@pytest.mark.parametrize("body, why", [
    ("# nothing", "no table"),
    (TABLE.format("|1|GPT-7|0.98|").replace("Score %", "Score"), "columns"),
    (TABLE.format("|1|GPT-7|98.3%|940|"), "cannot be read"),
    (TABLE.format("|1|GPT-7|983|940|"), "not a percentage"),
])
def test_nyt_connections_failures(body, why):
    with pytest.raises(SourceError, match=why):
        run(nyt_connections, body.encode())


def config(model="gpt-7", effort="max", passed=300, n=452, harness="mini-swe-agent", **more):
    return {"config": f"{model}-{effort}", "model": model, "provider": "openai", "reasoning_effort": effort, "harness": harness,
            "n_attempted": n, "n_passed": passed, "pass_rate": passed / n, **more}


def test_deepswe():
    rows, context, asked = run(deepswe, {"n_tasks_in_set": 113, "rows": [
        config(), config(effort="low", passed=200), config("new", n=100, passed=50), config("other", harness="codex"), config("plain", effort=None, provider=None)]})
    assert asked == [deepswe.URL]
    assert [(r.model, r.score, r.setting, r.publisher) for r in rows] == [
        ("gpt-7", round(300 / 452, 6), "max, mini-swe-agent", "openai"), ("gpt-7", round(200 / 452, 6), "low, mini-swe-agent", "openai"),
        ("plain", round(300 / 452, 6), "effort not stated, mini-swe-agent", "")]
    assert context.dropped == {"not run often enough yet": 1, "in another harness": 1}


@pytest.mark.parametrize("change, why", [({"n_tasks_in_set": 120}, "another version"), ({"rows": [config(pass_rate=66.4)]}, "is not 300 of 452")])
def test_deepswe_failures(change, why):
    with pytest.raises(SourceError, match=why):
        run(deepswe, {"n_tasks_in_set": 113, "rows": [config()], **change})
