"""Terminal-Bench, Bug Hunt Bench, SkillsBench and OpenRouter: offline, on small made-up files."""
import hashlib
import json
import subprocess

import pytest

from benchgap.sources import bug_hunt_bench, checks, openrouter, skillsbench, terminal_bench
from benchgap.sources.rows import Context, Row, SourceError, best
from test_sources import DAY, Answer, client


def run(adapter, *bodies, **context):
    """The adapter's rows and context, when its requests get these bodies in turn."""
    answers = [Answer(b if isinstance(b, bytes) else json.dumps(b).encode(), {"ETag": '"v1"'}) for b in bodies]
    c, asked, _ = client(*answers)
    context = Context(today=DAY, **context)
    rows = adapter.fetch(c, context)
    checks.valid(best(rows), adapter.CONTINUES | adapter.BOARDS.keys())
    return rows, context, [r.full_url for r in asked]


# --- Terminal-Bench -------------------------------------------------------------


def bench(**files):
    """Terminal-Bench's rows, when its repository has these files."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(terminal_bench, "download", lambda: ("abc", {name: json.dumps(body).encode() for name, body in sorted(files.items())}))
        rows, context, _ = run(terminal_bench)
    return rows, context


def submission(model="openai/gpt-7", label="GPT-7", maker="OpenAI", effort="max", solved=165, trials=330, version="4-1-0", **metrics):
    return {
        "leaderboard": version, "source_filter": {"model_name": model} if model else None,
        "metadata": {"model_display": {"label": label}, "model_org": {"label": maker}, "agent_display": {"label": "Codex"},
                     "reasoning_effort": effort, "date": "2026-12-11"},
        "metrics": {"accuracy": round(100 * solved / trials, 2), "successes": solved, "n_trials": trials, **metrics},
    }


NAME = "2026-12-12-4-1-0-openai-gpt-7-max-codex.json"


def test_terminal_bench():
    old = submission(version=None)
    del old["leaderboard"]
    rows, context = bench(**{
        "2026-08-26-old.json": old, "2026-11-10-plain.json": submission("anthropic/claude-opus-7", "Opus 7", "Anthropic", "none"),
        "2026-11-14-4-0-0-x.json": None, NAME: submission(), "2026-12-13-4-1-0-y.json": submission(None, "GLM 7", "Z.ai", trials=100, solved=50),
        "2027-01-01-5-0-0-z.json": None})       # those of another version by name are not read
    claude, gpt = rows
    assert (claude.model, claude.name, claude.score, claude.publisher) == ("anthropic/claude-opus-7", "Claude Opus 7", 0.5, "Anthropic")
    assert (gpt.model, gpt.run_date, gpt.setting) == ("openai/gpt-7", "2026-12-11", "max, Codex")
    assert gpt.source_url == f"https://github.com/harbor-framework/terminal-bench/blob/main/leaderboard/submissions/{NAME}"
    assert 0 < claude.rank < gpt.rank       # 'none' is an effort not stated, not the lowest
    assert context.upstream == "abc"
    assert context.dropped == {"another version of the benchmark": 3, "no score yet, or not on all tasks": 1}
    assert context.reviews.keys() == {"Terminal-Bench 5.0.0"}   # not 4.0


def test_terminal_bench_without_a_model_id():
    (row,), _ = bench(**{NAME: submission(None, "GLM 7", "Z.ai")})
    assert (row.model, row.publisher) == ("GLM 7", "Z.ai")


@pytest.mark.parametrize("body, why", [
    (submission(accuracy=0.5), "is not 0.5000"),       # a fraction, not a percentage
    (submission(effort="ultra"), "ultra"),
    ({"leaderboard": "4-1-0", "metadata": {}}, "metrics"),
])
def test_terminal_bench_failures(body, why):
    with pytest.raises(SourceError, match=why):
        bench(**{NAME: body})


def test_terminal_bench_reads_its_files_from_git(tmp_path):
    folder = tmp_path / terminal_bench.FOLDER
    folder.mkdir(parents=True)
    for name in ("b.json", "a.json", "README.md"):
        (folder / name).write_text(name)
    (folder / "link.json").symlink_to("/etc/hostname")
    git = lambda *args: subprocess.run(["git", "-C", tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.com", *args],  # noqa: E731
                                       check=True, capture_output=True, text=True).stdout.strip()
    git("init", "--quiet", "--initial-branch=main")
    git("add", ".")
    git("-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "runs")
    assert terminal_bench.download(tmp_path.as_uri()) == (      # a link is what it says, not what it leads to
        git("rev-parse", "HEAD"), {"a.json": b"a.json", "b.json": b"b.json", "link.json": b"/etc/hostname"})
    with pytest.MonkeyPatch.context() as patch, pytest.raises(SourceError, match="larger than 5"):
        patch.setattr(terminal_bench, "MAX_BYTES", 5)
        terminal_bench.download(tmp_path.as_uri())
    with pytest.raises(SourceError, match="nowhere"):
        terminal_bench.download((tmp_path / "nowhere").as_uri())


# --- Bug Hunt Bench -------------------------------------------------------------


def hunt(model="GPT-7", fixed=63, effort="max", **more):
    return {"id": model, "model": model, "vendor": "OpenAI", "harness": "Codex CLI", "effort": effort, "effort_status": "first_party",
            "date": "2026-12-11", "fixed": fixed, "repo1_fixed": 20, "repo2_fixed": fixed - 20, "n_runs": 3, "superseded": None, **more}


def board(*runs, planted=105):
    return {"meta": {"planted_total": planted}, "runs": list(runs)}


def test_bug_hunt_bench():
    rows, context, _ = run(bug_hunt_bench, board(
        hunt(), hunt(fixed=70, effort="xhigh"), hunt(fixed=65, n_runs=1), hunt("Opus 7", vendor="Anthropic", effort="default"),
        hunt(fixed=90, superseded="by the mean of 3"), hunt("Gemma 7 4-bit"), hunt(effort_status="clamped"),
        hunt(harness="Gemini CLI (retired) + gateway")))
    scores = {r.model: r for r in best(rows)}
    assert scores.keys() == {"GPT-7", "Claude Opus 7"}
    # of 105 bugs, not of 100; the highest effort before the highest score, and three runs before one
    assert scores["GPT-7"].score == 0.6 and scores["GPT-7"].setting == "max, Codex CLI, mean of 3 runs"
    assert sum(context.dropped.values()) == 4 and context.upstream == "v1"


def test_bug_hunt_bench_never_mixes_divisors():
    frozen = {("gpt-7", "bug-hunt-bench"): 0.63, ("gpt-6", "bug-hunt-bench"): 0.4, ("gpt-5", "other"): 0.4}
    names = {"GPT-7": "gpt-7", "GPT-6": "gpt-6"}
    with pytest.raises(SourceError, match="no score for gpt-6: "):      # half of them
        run(bug_hunt_bench, board(hunt()), baseline=frozen, resolve=names.get)
    rows, _, _ = run(bug_hunt_bench, board(hunt()), baseline=frozen, resolve=names.get, accepted=True)
    assert {r.model: r.score for r in rows} == {"GPT-7": 0.6, "gpt-6": round(40 / 105, 6)}
    rows, _, _ = run(bug_hunt_bench, board(hunt(), hunt("GPT-6", 42)), baseline=frozen, resolve=names.get)
    assert [r.score for r in rows] == [0.6, 0.4]


def test_bug_hunt_bench_goes_on_without_a_withdrawn_model():
    """One model that the author took out does not stop the others, and its frozen score is divided by 105 too."""
    names = {f"GPT-{i}": f"gpt-{i}" for i in range(6)}
    frozen = {(slug, "bug-hunt-bench"): 0.42 for slug in names.values()}
    rows, context, _ = run(bug_hunt_bench, board(*(hunt(n, 50) for n in [*names][1:]), hunt("GPT-7", 84)), baseline=frozen, resolve=names.get)
    got = {r.model: (r.score, r.tier) for r in rows}
    assert got["gpt-0"] == (0.4, "archived") and got["GPT-7"] == (0.8, "") and len(got) == 7
    assert next(r for r in rows if r.model == "gpt-0").retrieved_at == "2026-12-31"
    assert context.reviews.keys() == {"gpt-0 on bug-hunt-bench"}


@pytest.mark.parametrize("data, why", [
    (board(hunt(), planted=120), "another version"),
    (board(hunt(fixed=106)), "106 fixed"),
    (board(hunt(repo1_fixed=1)), "sum of both"),
])
def test_bug_hunt_bench_failures(data, why):
    with pytest.raises(SourceError, match=why):
        run(bug_hunt_bench, data)


# --- SkillsBench ----------------------------------------------------------------

EXTRAS = """/** reviewed v1.1 snapshot, fixed 87x3 denominator */
export const PERF: Record<string, PerfEntry> = {
  "OpenHands|GPT-7": { configId: "oh-gpt7", family: "openai",
    no: { rate: 51.5, ci: 6.1, minutes: 8.4 },
    withSkills: { rate: 67.3, ci: 5.7, minutes: 8.4 },
    invocation: 92.0 },
  "Claude Code|Opus 7": { configId: "cc-opus7", family: "anthropic",
    withSkills: { rate: 55.9, ci: 9.0, minutes: 14.5 } },
  "OpenHands|Opus 7": { configId: "oh-opus7", family: "anthropic",
    withSkills: { rate: 60, ci: 9.0, minutes: 14.5 } },
};
export const SELFGEN: Record<string, number> = { "Codex|GPT-7": 35.5 };
"""


def test_skillsbench():
    rows, context, _ = run(skillsbench, EXTRAS.encode())
    assert {(r.model, round(r.score, 6), r.setting, r.publisher) for r in best(rows)} == {
        ("GPT-7", 0.673, "OpenHands", "openai"), ("Claude Opus 7", 0.6, "OpenHands", "anthropic")}
    assert len(rows) == 3 and context.upstream == "v1"


@pytest.mark.parametrize("old, new, why", [
    ("v1.1", "v1.2", "version 1.1"), ("rate: 55.9, ci", "rate: n/a, ci", "only 2 of 3"), ("67.3", "167.3", "not a percentage"),
    ("export const PERF", "", ""),
])
def test_skillsbench_failures(old, new, why):
    text = EXTRAS.replace(old, new).encode()
    if why:
        with pytest.raises(SourceError, match=why):
            run(skillsbench, text)
    else:
        assert len(run(skillsbench, text)[0]) == 3      # the code around the entries does not matter


def test_skillsbench_unit():
    text = EXTRAS.replace("67.3", "0.67").replace("55.9", "0.56").replace("rate: 60", "rate: 0.6")
    with pytest.raises(SourceError, match="fractions now"):
        run(skillsbench, text.encode())


# --- OpenRouter -----------------------------------------------------------------


def host(model="openai/gpt-7", provider="OpenAI", accuracy=0.9, **more):
    return {"benchmark": "gpqa_diamond", "model_slug": model, "model_permaslug": f"{model}-20261201", "model_name": "OpenAI: GPT-7",
            "provider_name": provider, "accuracy": accuracy, "total_questions": 198,
            "last_run_timestamp": "2026-12-02T10:00:00.000Z", **more}


def exports(*rows, day="2027-01-01", licence="CC BY 4.0", sets=("benchmark-leaderboard",), url=openrouter.BASE, **manifest):
    """Its index, the manifest and the dated file."""
    body = json.dumps({"license": {"name": licence}, "rows": list(rows)}).encode()
    return [
        {"license": {"name": "CC BY 4.0"}, "datasets": [{"id": s, "latest_manifest_url": f"{openrouter.BASE}{s}/latest.manifest.json"} for s in sets]},
        {"schema_version": "v1", "snapshot_date": day, "row_count": len(rows),
         "files": {"json": {"url": f"{url}benchmark-leaderboard/{day}.json", "sha256": hashlib.sha256(body).hexdigest()}}, **manifest},
        body,
    ]


def test_openrouter():
    rows, context, asked = run(openrouter, *exports(
        host(), host(provider="Azure", accuracy=0.92), host(provider="Third", accuracy=0.91), host(provider="auto-routing", accuracy=0.1),
        host(provider="Short", accuracy=0.2, total_questions=100),
        host("z-ai/glm-7", "auto-routing", 0.8, model_name="Z.ai: GLM 7"),              # the only row: used
        host("x/short", total_questions=60), *(host("x/split", str(i), a) for i, a in enumerate((0.6, 0.61, 0.8, 0.81))),
        host(None, "P", 0.5, model_permaslug="x/gone-20260101", model_name=None),
        host(benchmark="tau_bench_verified_airline"), host(benchmark="mmlu_pro"),
        sets=("benchmark-leaderboard", "rankings-daily", "arena")))
    got = {r.model: r for r in rows}
    assert got.keys() == {"openai/gpt-7", "z-ai/glm-7", "x/gone-20260101"}
    gpt = got["openai/gpt-7"]
    assert (gpt.score, gpt.setting, gpt.name, gpt.publisher) == (0.91, "median of 3 hosts", "GPT-7", "OpenAI")
    assert (gpt.run_date, gpt.benchmark) == ("2026-12-02", "openrouter-gpqa-diamond")
    assert got["z-ai/glm-7"].publisher == "Z.ai"
    assert context.dropped == {"not run on all questions": 1, "the hosts disagree on it": 1, "tau2-bench airline: too noisy": 1}
    assert context.reviews.keys() == {"OpenRouter's benchmark mmlu_pro", "OpenRouter's export arena"}
    assert context.upstream == "2027-01-01" and asked[-1].endswith("/2027-01-01.json")      # the dated file, not the alias


def test_openrouter_does_not_trust_a_single_host_that_may_be_broken():
    frozen = {("glm-7", "gpqa-diamond"): 0.9, ("glm-7", "gpqa"): 0.88, ("glm-7", "aa-gpqa-diamond"): 0.5, ("glm-8", "gpqa"): 0.75}
    rows, _, _ = run(openrouter, *exports(
        host("x/fin", "DeepInfra", 0.158974), host("x/new", "Google", 0.9), host("z-ai/glm-7", "One", 0.5), host("z-ai/glm-8", "One", 0.63),
        host("x/small", "A", 0.26), host("x/small", "B", 0.27)),
        baseline=frozen, resolve={"z-ai/glm-7": "glm-7", "z-ai/glm-8": "glm-8"}.get)
    held = {r.model: r.held for r in rows}
    assert "guessing" in held["x/fin"] and "other scores" in held["z-ai/glm-7"]
    assert not held["x/new"] and not held["z-ai/glm-8"] and not held["x/small"]     # two hosts agree: a small model


def test_openrouter_scores_that_age_out():
    was = [Row(m, openrouter.BENCHMARK, 0.7, openrouter.PAGE, run_date=d) for m, d in (
        ("old", "2026-10-04"), ("withdrawn", "2026-10-05"), ("openai/gpt-7", "2026-09-01"))]       # DAY is 90 days after the first
    rows, context, _ = run(openrouter, *exports(host()), last_good=was)
    assert {(r.model, r.score) for r in rows} == {("openai/gpt-7", 0.9), ("old", 0.7)} and not context.closed
    rows, context, _ = run(openrouter, *exports(), last_good=was[:1])
    assert [r.model for r in rows] == ["old"] and context.closed.keys() == {openrouter.BENCHMARK}


@pytest.mark.parametrize("bodies, why", [
    (exports(host())[:2] + [b'{"rows": []}'], "checksum"),
    (exports(host(), row_count=2), "the manifest says 2"),
    (exports(host(), day="2026-12-01"), "the newest export is of 2026-12-01"),
    (exports(host(), licence="proprietary"), "licence"),
    (exports(host(), schema_version="v2"), "schema v2"),
    (exports(host(), url="https://example.org/"), "not one of the exports"),
    (exports(host(accuracy=90.0)), "90.0"),
    (exports(host(), sets=("rankings-daily",)), "no benchmark-leaderboard"),
])
def test_openrouter_failures(bodies, why):
    with pytest.raises(SourceError, match=why):
        run(openrouter, *bodies)
