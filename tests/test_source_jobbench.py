"""The adapter of JobBench (benchgap.sources.jobbench), on small made-up files."""
import pytest

from benchgap.sources import jobbench
from benchgap.sources.rows import SourceError, best
from test_source_owners import run


def entry(name, score, framework="OpenCode", family="OpenAI", **more):
    return {"displayName": name, "framework": framework, "family": family, "overallScore": score, **more}


def file(*runs, tasks=65, models=None):
    return {"leaderboard": list(runs), "totalTasks": tasks, "totalModels": len(runs) if models is None else models}


OLD = file(entry("GPT-5", 45, "Codex CLI", tasksEvaluated=65, totalScore=1980, maxScore=4500))


def test_scores():
    rows, context, asked = run(jobbench, file(
        entry("GPT-7", 75.4), entry("GPT-5", 50, tasksEvaluated=65, totalScore=0, maxScore=0),
        entry("GLM 7", 61.42, "", "Zhipu", tasksEvaluated=61, totalScore=2764, maxScore=4500),
        entry("GPT-6", 48, tasksEvaluated=40)), OLD)
    assert [url.rsplit("/", 1)[1] for url in asked] == ["leaderboard.json", "leaderboard-codex.json"]
    glm, gpt5, gpt7 = best(rows)
    assert (gpt7.model, gpt7.score, gpt7.setting, gpt7.publisher) == ("GPT-7", 0.754, "OpenCode", "OpenAI")
    assert (glm.score, glm.setting) == (0.6142, "harness not stated")
    assert (gpt5.score, gpt5.setting) == (0.45, "Codex CLI")      # its maker's harness first, even if lower
    assert gpt7.source_url == "https://job-bench.github.io/" and gpt5.source_url.endswith("/leaderboard-codex.json")
    assert context.dropped == {"not run on all tasks": 1} and context.upstream == "v1 v1"


@pytest.mark.parametrize("body, why", [
    (file(entry("GPT-7", 75.4), tasks=130), "130 tasks"),
    (file(entry("GPT-7", 75.4), models=2), "1 models, not 2"),
    (file(entry("GPT-7", 0.754)), "fractions"),
    (file(entry("GPT-7", 754)), "not a percentage"),
    (file(entry("GPT-7", 75.4, totalScore=2000, maxScore=4500)), "2000 of 4500"),
])
def test_failures(body, why):
    with pytest.raises(SourceError, match=why):
        run(jobbench, body, OLD)
