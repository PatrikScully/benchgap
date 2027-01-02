"""ResearchClawBench: offline, on small made-up files."""
import pytest

from benchgap.sources import researchclawbench
from benchgap.sources.rows import SourceError
from test_source_owners import run

TASKS = [f"Math_{i:03}" for i in range(40)]


def runs(model="GPT-7", score=20, tasks=40):
    return {t: {"score": score, "run_id": f"{t}_2026120{i % 9 + 1}_160234", "model_display": model} for i, t in enumerate(TASKS[:tasks])}


def board(tasks=TASKS, **scores):
    return {"tasks": tasks, "scores": scores}


def harness(model, **kw):
    return {f"ResearchHarness ({model})": runs(model, **kw)}


def test_researchclawbench():
    mixed = harness("GLM-7", score=10)
    first, second, *_ = mixed["ResearchHarness (GLM-7)"].values()
    first["score"], second["score"] = None, 49      # no score is not a 0
    rows, context, asked = run(researchclawbench, board(**{
        "Codex CLI": runs(), "ResearchClaw (2.0)": runs(), **harness("GPT-7"), **mixed, **harness("Opus 7", tasks=29)}))
    gpt, glm = rows
    assert (gpt.model, gpt.score, gpt.setting, gpt.run_date) == ("GPT-7", 0.2, "ResearchHarness, 40 of 40 tasks", "2026-12-09")
    assert (glm.model, glm.score, glm.setting) == ("GLM-7", 0.11, "ResearchHarness, 39 of 40 tasks")
    assert context.dropped == {"an agent product, not a model": 2, "too few tasks with a score": 1}
    assert context.upstream == "v1" and asked == [researchclawbench.URL]


def test_researchclawbench_without_a_date():
    made = harness("GPT-7")
    for r in made["ResearchHarness (GPT-7)"].values():
        r["run_id"] = "Math_000_165843_2f"
    (row,), _, _ = run(researchclawbench, board(**made))
    assert row.run_date == ""


@pytest.mark.parametrize("body, why", [
    (board(TASKS[:39], **harness("GPT-7", tasks=39)), "39 tasks, not 40"),
    (board([*TASKS[:39], "Art_000"], **harness("GPT-7")), "not in the list"),
    (board(**{"ResearchHarness (2.0)": runs()}), "runs of another model"),
    (board(**harness("GPT-7", score=101)), "not in 0 to 100"),
    (board(**harness("GPT-7", score=0.2)), "fractions now"),
    (board(), "fractions now"),
])
def test_researchclawbench_failures(body, why):
    with pytest.raises(SourceError, match=why):
        run(researchclawbench, body)
