"""ProgramBench: offline, on a small made-up registry in git."""
import json
import subprocess

import pytest

from benchgap.sources import checks, programbench
from benchgap.sources.programbench import ALMOST, RESOLVED
from benchgap.sources.rows import Context, SourceError, best
from test_sources import DAY

TASKS = [f"owner__task{i}.abc" for i in range(200)]


def manifest(model="GPT 7 (max)", owner="ProgramBench", agent="mini-SWE-agent", kind="single-agent", more='  release_date: "2026-12-11"\n'):
    return f"""# model: "a comment"
submission_id: "x"
submitter:
  name: "{owner}"
  contact: "@programbench"    # email or @github

system:
  agent: "{agent}"                   # scaffold/harness; "none" for a pure human submission
  is_os_model: false
  model: "{model}"                   # display name used on the leaderboard
{more}  provider: "OpenAI"
  type: "{kind}"              # single-agent | multi-agent | other
"""


def scores(full=20, almost=30, rest=0.5, n=200):
    """So many tasks with every test passed, so many with 95%, and the others."""
    return dict(zip(TASKS[:n], [1.0] * full + [0.95] * almost + [rest] * 200))


@pytest.fixture
def registry(tmp_path, monkeypatch):
    """Runs the adapter on a repository with these runs: folder -> (manifest, scores)."""
    def run(runs, ignored=None):
        files = {"ignored_tests.json": json.dumps({t: [] for t in TASKS} | (ignored or {}) if ignored != {} else {})}
        for name, (about, result) in runs.items():
            files[f"submissions/{name}/submission.yaml"] = about
            files[f"submissions/{name}/_stats/score.json"] = result if isinstance(result, str) else json.dumps(result)
        for path, text in files.items():
            (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / path).write_text(text)
        git = lambda *args: subprocess.run(["git", "-C", tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.com", *args],  # noqa: E731
                                           check=True, capture_output=True, text=True).stdout.strip()
        git("init", "--quiet", "--initial-branch=main")
        git("add", ".")
        git("-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "runs")
        init = programbench.Registry.__init__
        monkeypatch.setattr(programbench.Registry, "__init__", lambda self, folder: init(self, folder, tmp_path.as_uri()))
        context = Context(today=DAY)
        rows = programbench.fetch(None, context)
        checks.valid(best(rows), programbench.BOARDS.keys())
        assert context.upstream == git("rev-parse", "HEAD")
        return rows, context
    return run


def test_programbench(registry):
    rows, context = registry({
        "20261213_mini_gpt-7-max": (manifest(), scores()),
        "20261201_mini_gpt-7": (manifest("GPT 7", more=""), scores(60)),       # no effort stated, no release date
        "20261202_mini_gpt-7-high": (manifest("GPT 7 (high reasoning)"), scores(70, n=190)),
        "20261214_x": (manifest(owner="Somebody"), scores()), "20261215_x": (manifest(agent="Codex"), scores()),
        "20261216_x": (manifest(kind="multi-agent"), scores()), "20261217_x": (manifest(), scores(n=100)),
    })
    assert len(rows) == 6
    got = {r.benchmark: r for r in best(rows)}
    top = got[RESOLVED]     # the highest effort, not the highest score
    assert (top.model, top.score, got[ALMOST].score) == ("GPT 7", 0.1, 0.25)
    assert (top.setting, top.run_date, top.release, top.publisher) == ("max, mini-SWE-agent", "2026-12-13", "2026-12-11", "OpenAI")
    assert top.source_url == "https://github.com/ProgramBench/submissions/tree/main/submissions/20261213_mini_gpt-7-max"
    high = next(r for r in rows if r.setting.startswith("high"))
    assert high.score == 70 / 200       # a task that is missing is not solved
    assert next(r for r in rows if r.setting.startswith("effort")).release == ""
    assert context.dropped == {"not run by the benchmark's owner": 1, "in another harness": 2, "not run on all tasks": 1}


def test_programbench_leaves_out_ignored_tests(registry):
    tests = {**{f"t{i}": True for i in range(19)}, "t19": False, "bad": False}
    rows, _ = registry({"20261213_x": (manifest(), {
        **scores(0, 0), TASKS[0]: tests, TASKS[1]: {"a": True, "bad": False}, TASKS[2]: {"bad": True}, TASKS[3]: tests})},
        ignored={t: ["bad"] for t in TASKS[:3]})
    assert {r.benchmark: r.score for r in rows} == {RESOLVED: 1 / 200, ALMOST: 2 / 200}    # the fourth: 19 of 21


@pytest.mark.parametrize("about, result, why", [
    (manifest(), {**scores(), TASKS[0]: 95.0}, "95.0 is not a fraction"),
    (manifest(), {**scores(), TASKS[0]: True}, "True is not a fraction"),
    (manifest(), {**scores(), TASKS[0]: {"t": 0.5}}, "neither passed nor failed"),
    (manifest(), {**scores(), "owner__new.abc": 1.0}, "owner__new.abc"),
    (manifest(), scores(almost=0, rest=0.0), "only solved or not"),
    (manifest(), [1.0], "not by task"),
    (manifest(), "<html>", "score.json: Expecting value"),
    (manifest().replace("  model:", "  llm:"), scores(), "no model in its manifest"),
])
def test_programbench_failures(registry, about, result, why):
    with pytest.raises(SourceError, match=why):
        registry({"20261213_x": (about, result)})


def test_programbench_another_version(registry):
    with pytest.raises(SourceError, match="0 tasks, not 200"):
        registry({"20261213_x": (manifest(), scores())}, ignored={})


def test_programbench_bounds(registry, monkeypatch, tmp_path):
    with pytest.raises(SourceError, match="nowhere"):
        programbench.Registry(str(tmp_path), (tmp_path / "nowhere").as_uri())
    monkeypatch.setattr(programbench, "MAX_BYTES", 5)
    with pytest.raises(SourceError, match="larger than 5"):
        registry({"20261213_x": (manifest(), scores())})
