"""AutoRLBench: offline, on small made-up files."""
import pytest

from benchgap.sources import autorlbench
from benchgap.sources.rows import SourceError
from test_source_owners import run


def line(model="GPT-7", issue=0.25, solution=0.5, issue_tasks=74, solution_tasks=26, **more):
    return {"model": model, "agent": "Codex", "issue": issue, "solution": solution, "overall": (issue + solution) / 2,
            "issue_tasks": issue_tasks, "solution_tasks": solution_tasks, **more}


def board(*lines, **metadata):
    return {"leaderboard": list(lines), "metadata": {
        **autorlbench.SCORED, "scoring": "Issue = avg@3 over the three evaluation rounds", "issue_tasks": 74, "solution_tasks": 26, **metadata}}


def test_autorlbench():
    rows, context, asked = run(autorlbench, board(
        line(), line("GLM-7", 0, 0.1, solution_tasks=24), line("HY7", issue_tasks=54)))
    assert [(r.model, r.score) for r in rows] == [("GPT-7", 0.375), ("GLM-7", 0.05)]
    assert rows[0].setting == "Codex, 74 issue and 26 solution tasks"
    assert context.dropped == {"not run on all tasks yet": 1}
    assert context.upstream == "v1" and asked == [autorlbench.URL]


@pytest.mark.parametrize("body, why", [
    (board(line(), protocol="autorlbench-issue-v3"), "protocol is 'autorlbench-issue-v3'"),
    (board(line(), score_metric="core_pass"), "score_metric"),
    (board(line(), judge_model="gpt-7"), "judge_model"),
    (board(line(), scoring="Issue = one round"), "scored in another way"),
    (board(line(), issue_tasks=7), "only"),
    (board(line(issue=25, solution=50)), "not fractions"),
    (board(line(overall=0.3)), "not the mean"),
])
def test_autorlbench_failures(body, why):
    with pytest.raises(SourceError, match=why):
        run(autorlbench, body)
