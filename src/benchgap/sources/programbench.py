"""ProgramBench, from its owner's registry of submissions (MIT): for each run a manifest, and which
hidden tests each of the 200 tasks passed.

Two boards, both new: programs fully resolved (every test passes), the owner's primary metric, and almost
resolved (at least 95% of them pass), which it shows beside it while the first is near 0 for most models.
Not its third number, the mean share of tests: its page calls that "extremely misleading" as a score, since
every program has very simple tests.

Neither continues the site's 'programbench'. That column is what makers report of their own models, in
harnesses of their own and as different metrics: for some the mean share of tests (Claude Opus 5.5 91.2%,
here 87.7%), for others almost resolved (Amazon Ergo, GLM-5.3, Muse Wonder). The owner says of those numbers
that they are "not directly comparable to the leaderboard or to each other". Here all runs are the owner's own,
in mini-SWE-agent.

On 2027-01-01 both numbers were those of its page for all 45 runs there, but for Claude Sonnet 4.6, 1.5%
almost resolved here and 1.0% there.
"""
from __future__ import annotations

import json
import re
import tempfile

from .http import Client
from .identity import EFFORT_RANK, EFFORTS
from .rows import Board, Context, Row, SourceError, require
from .upstream import clone, git

ID = "programbench"
MIN_ROWS = 70
CONTINUES: set[str] = set()
RESOLVED, ALMOST = "programbench-resolved", "programbench-almost-resolved"
PAGE = "https://programbench.com/extended/"
ABOUT = ("Rebuilding 200 command-line programs from the executable and its documentation, without internet, in the"
         " mini-SWE-agent harness. ")
BOARDS = {
    RESOLVED: Board("ProgramBench, fully resolved", "coding", PAGE,
                    f"{ABOUT}Only programs that pass all hidden tests count. Run by the benchmark's owner.", "published"),
    ALMOST: Board("ProgramBench, almost resolved", "coding", PAGE,
                  f"{ABOUT}Programs that pass at least 95% of the hidden tests count. Run by the benchmark's owner.", "published"),
}
PASSES = {RESOLVED: 1.0, ALMOST: 0.95}      # the share of its tests a program has to pass

GIT = "https://github.com/ProgramBench/submissions"
FOLDER = "submissions"
IGNORED = "ignored_tests.json"      # by task: tests found to be bad, which do not count
MANIFEST, SCORES = "submission.yaml", "_stats/score.json"
MAX_BYTES = 60_000_000  # of one file: a run with every test by name has 22 MB, and packs to half a MB
TASKS = 200
MIN_TASKS = 180         # a task that is missing counts as not solved, as on its page: runs had 192 or more
OWNER, HARNESS = "ProgramBench", "mini-SWE-agent"
# 'Claude Opus 5.5 (xhigh)', 'GPT-5.5 (high reasoning)'
EFFORT = re.compile(rf"(.+?) \(({EFFORTS})(?: reasoning)?\)")


class Registry:
    """The repository's files at its newest commit, from git in one request of 20 MB. Nothing is checked
    out: that would be 660 MB, so each file is read from the pack when it is its turn."""

    def __init__(self, folder: str, url: str = GIT):
        self.folder, self.url = folder, url
        self.commit = clone(folder, url)
        self.sizes = {}
        for line in self.git("ls-tree", "-r", "-l", "-z", "HEAD").decode().split("\0"):
            about, _, path = line.partition("\t")
            if about.startswith("100"):     # a file, no link
                self.sizes[path] = int(about.split()[3])

    def git(self, *args: str) -> bytes:
        return git(self.folder, self.url, *args)

    def runs(self) -> list[str]:
        return sorted(m[1] for path in self.sizes if (m := re.fullmatch(rf"{FOLDER}/([\w.-]+)/{MANIFEST}", path)))

    def read(self, path: str) -> bytes:
        require(path in self.sizes, f"there is no {path}")
        require(self.sizes[path] <= MAX_BYTES, f"{path}: larger than {MAX_BYTES} bytes")
        return self.git("cat-file", "blob", f"HEAD:{path}")


def fetch(_: Client, context: Context) -> list[Row]:
    with tempfile.TemporaryDirectory() as folder:
        registry = Registry(folder)
        context.upstream = registry.commit
        ignored = {task: set(tests) for task, tests in load(registry, IGNORED).items()}
        require(len(ignored) == TASKS, f"{len(ignored)} tasks, not {TASKS}: another version of the benchmark")
        return [row for run in registry.runs() for row in read(registry, run, ignored, context)]


def load(registry: Registry, path: str) -> dict:
    try:
        data = json.loads(registry.read(path))
    except ValueError as e:
        raise SourceError(f"{path}: {e}") from e
    require(isinstance(data, dict), f"{path}: not by task")
    return data


def value(manifest: str, name: str, run: str, default: str | None = None) -> str:
    """A line of the manifest, '  model: "GPT 6 Sol (max)"  # a comment': there is no YAML in the standard library."""
    found = re.findall(rf'^  {name}: *"([^"\n]*)" *(?:#.*)?$', manifest, re.M)
    if not found and default is not None:
        return default
    require(len(found) == 1, f"{run}: no {name} in its manifest, or several")
    return found[0]


def read(registry: Registry, run: str, ignored: dict[str, set[str]], context: Context) -> list[Row]:
    manifest = registry.read(f"{FOLDER}/{run}/{MANIFEST}").decode("utf-8", "replace")
    if value(manifest, "name", run) != OWNER:
        context.drop("not run by the benchmark's owner")
        return []
    if value(manifest, "agent", run) != HARNESS or value(manifest, "type", run) == "multi-agent":
        context.drop("in another harness")
        return []
    tasks = load(registry, f"{FOLDER}/{run}/{SCORES}")
    unknown = tasks.keys() - ignored.keys()
    require(not unknown, f"{run}: tasks the benchmark does not have: {', '.join(sorted(unknown)[:3])}")
    if len(tasks) < MIN_TASKS:
        context.drop("not run on all tasks")
        return []
    passed = [share(result, ignored[task], f"{run}, {task}") for task, result in tasks.items()]
    require(len({*passed}) > 2, f"{run}: no shares of tests passed any more, only solved or not")
    full = value(manifest, "model", run)
    effort = EFFORT.fullmatch(full)
    return [Row(
        model=effort[1] if effort else full, benchmark=benchmark,
        score=sum(s >= least for s in passed) / TASKS,
        source_url=f"{GIT}/tree/main/{FOLDER}/{run}",
        rank=EFFORT_RANK[effort[2] if effort else ""], setting=f"{effort[2] if effort else 'effort not stated'}, {HARNESS}",
        run_date=re.sub(r"(\d{4})(\d\d)(\d\d)_.*", r"\1-\2-\3", run),
        release=value(manifest, "release_date", run, ""), publisher=value(manifest, "provider", run),
    ) for benchmark, least in PASSES.items()]


def share(result: object, ignored: set[str], what: str) -> float:
    """The share of a task's tests that passed: of those by name without the ignored ones, or as it is given."""
    if isinstance(result, dict):
        kept = [passed for test, passed in result.items() if test not in ignored]
        require(all(type(passed) is bool for passed in kept), f"{what}: a test that neither passed nor failed")
        return sum(kept) / len(kept) if kept else 0.0
    require(type(result) in (int, float) and 0 <= result <= 1, f"{what}: {result!r} is not a fraction")
    return result
