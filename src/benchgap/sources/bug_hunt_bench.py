"""Bug Hunt Bench, from its author's repository (MIT): data/benchmark.json.

The score is the number of planted bugs a model fixed, out of 105 (45 and 60 in two
repositories), mostly as the mean of some runs. The site's frozen column divided that
number by 100, so it was 5% too high: GPT-6.3 Astra's 64.7 bugs are 0.616, not 0.647.
Here it is divided by 105. On 2027-01-01 it had all 39 models of the frozen column, and
apart from the divisor 36 were the same; the other three had been run again. Two divisors
must not meet in one column: a model that the author withdraws or renames later gets its
frozen score back as on any other board, as archived, but divided by 105 (gone()).

A model's score is the one at its highest effort, of two at one effort the one with
more runs. The author warns that single runs differ by up to 9 bugs.
"""
from __future__ import annotations

from .baseline import pins
from .http import Client
from .identity import EFFORT_RANK, full_name
from .rows import Context, Row, require

ID = "bug-hunt-bench"
MIN_ROWS = 50
BENCHMARK = "bug-hunt-bench"
CONTINUES = {BENCHMARK}
BOARDS = {}

URL = "https://raw.githubusercontent.com/phuryn/bug-hunt-bench/main/data/benchmark.json"
PAGE = "https://github.com/phuryn/bug-hunt-bench"
BUGS = 105
MAX_GONE = 0.2      # of the frozen models: more, and it is another list, or its names have changed
# 'default' and 'enabled': the route has no setting, or none that works
RANK = {**EFFORT_RANK, "default": EFFORT_RANK[""], "enabled": EFFORT_RANK[""]}


def fetch(client: Client, context: Context) -> list[Row]:
    answer = client.get(URL, max_bytes=20_000_000)
    context.upstream = answer.etag
    data = answer.json()
    planted = data["meta"]["planted_total"]
    require(planted == BUGS, f"{planted} planted bugs, not {BUGS}: another version of the benchmark")
    rows = [row for run in data["runs"] if (row := read(run, context))]
    return rows + gone(rows, context)


def gone(rows: list[Row], context: Context) -> list[Row]:
    """The frozen scores of the models that are not there any more, divided by 105 as well."""
    frozen = {slug: score for (slug, b), score in context.baseline.items() if b == BENCHMARK}
    left = sorted(frozen.keys() - {context.resolve(r.model) for r in rows})
    require(context.accepted or len(left) <= MAX_GONE * len(frozen), f"no score for {', '.join(left)}: another list, or other names?")
    for slug in left:
        context.review(f"{slug} on {BENCHMARK}", "no longer in the source, withdrawn or renamed: its score of 2026 is shown as archived")
    return [Row(model=slug, benchmark=BENCHMARK, score=round(100 * frozen[slug] / BUGS, 6), source_url=PAGE, tier="archived",
                setting="no longer in the source", retrieved_at=pins()["frozen"]) for slug in left]


def read(run: dict, context: Context) -> Row | None:
    model, maker = run["model"], run["vendor"]
    why = ("superseded by a later run" if run["superseded"]
           else "a quantised build" if model.endswith("-bit")
           else "ran at a lower effort than asked" if run["effort_status"] == "clamped"
           else "through a retired client" if "(retired)" in run["harness"] else "")
    if why:
        context.drop(why)
        return None
    fixed = run["fixed"]
    require(0 <= fixed <= BUGS and abs(run["repo1_fixed"] + run["repo2_fixed"] - fixed) < 0.11,
            f"{run['id']}: {fixed} fixed is not the sum of both repositories")
    model = full_name(model, maker)
    n = run["n_runs"]
    return Row(
        model=model, benchmark=BENCHMARK, score=fixed / BUGS, source_url=PAGE,
        rank=RANK[run["effort"]] + min(n, 40) / 100,
        setting=f"{run['effort']}, {run['harness']}, {f'mean of {n} runs' if n > 1 else 'one run'}",
        run_date=run["date"], name=model, publisher=maker,
    )
