"""SEC-bench Pro, by its authors: the two data files of its website, whose repository is under Apache-2.0
(nothing is said of the scores alone). Finding known vulnerabilities in JavaScript engines, and proving them.

Only version 260505, 183 tasks in V8 and SpiderMonkey: the site's scores are on it, and it is the one makers
report. The later version 260617 adds Linux and has other tasks.

results.json has the authors' own six runs. leaderboards.yaml has what others report, most of it copied from
the makers' model cards; Claude Opus 5 was run by AWS, to compare its own product with.

It continues the site's board, which has the makers' numbers too. Of the 13 scores both had on 2027-01-01,
10 were the same within 1 pp. The other three, all OpenAI's, by its model cards:
- GPT-5.6 Sol, 71.2 on the site, 79.1 here: the first is from its launch, with the benchmark's public grader. For
  the GPT-6 Astra card OpenAI ran the test again, with an improved grader, since the public one led to "an error
  ceiling". Its later cards compare their models with the second number, so that is the one to show.
- GPT-6 Sol (66.3, 68.85) and GPT-6 Luna (34.2, 51.75): the site has the models of September. Until 2026-11-24
  this file had those as well, each with its month; now it has only the updates of October, without one. They
  are other checkpoints, and denied in aliases/secbenchpro.json.
"""
from __future__ import annotations

import re

from .http import Client
from .identity import EFFORT_RANK, full_name
from .rows import Context, Row, fraction, percentages, require

ID = "secbenchpro"
MIN_ROWS = 20
BENCHMARK = "secbenchpro"
CONTINUES = {BENCHMARK}
BOARDS = {}

FILES = "https://raw.githubusercontent.com/SEC-bench/sec-bench.github.io/HEAD/data/"
PAGE = "https://sec-bench.github.io/"
VERSION = "260505"
TASKS = {"v8": 103, "firefox": 80}
TOTAL = sum(TASKS.values())
NOT_MODELS = {"AWS Continuum"}      # a product of several steps around a model

SECTION = "provider_reported_results"
REPORT = {"provider", "backend", "source_url", "open_source", "source_snapshot"}
MODEL = {"name", "pass_at_1", "agent", "effort", "provider", "show_agent", "solved_by_project"}
PAIR = re.compile(r"(\w+): +(\S.*)")
OWN_RUN = 10        # the authors' run of a model comes before any reported one


def fetch(client: Client, context: Context) -> list[Row]:
    reported = client.get(FILES + "leaderboards.yaml", max_bytes=5_000_000)
    own = client.get(FILES + "results.json", max_bytes=50_000_000)
    context.upstream = f"{reported.etag} {own.etag}"
    rows = [*runs(own.json()), *reports(read(reported.text()), context)]
    return percentages(rows)


def runs(data: dict) -> list[Row]:
    """The authors' own runs."""
    require(VERSION in data["snapshots"], f"results.json: no version {VERSION} any more")
    boards = {b["name"]: b for b in data["snapshots"][VERSION]["leaderboards"]}
    sizes = {name: b["instances"] for name, b in boards.items()}
    require(sizes == {"overall": TOTAL, **TASKS}, f"results.json: version {VERSION} has other tasks: {sizes}")
    rows = []
    for r in boards["overall"]["results"]:
        name, effort, counts = r["model"], r["effort"] or "", r["score_modes"]["headline"]
        require(counts["total"] == TOTAL and abs(r["resolved"] - 100 * counts["solved"] / TOTAL) < 0.06,
                f"{name}: {r['resolved']} is not {counts['solved']} of {TOTAL} tasks")
        rows.append(row(name, r["org"], r["resolved"], effort, r["agent"], "independent", OWN_RUN, r["date"]))
    return rows


def reports(given: list[dict], context: Context) -> list[Row]:
    """What makers and others report."""
    rows = []
    for report in given:
        for m in report["models"]:
            name, agent = m["name"], m.get("agent", "")
            if agent in NOT_MODELS:
                context.drop("a product around a model, not the model")
                continue
            require(("pass_at_1" in m) != ("solved_by_project" in m), f"{name}: no score, or two")
            if "pass_at_1" in m:
                score = number(m["pass_at_1"], name)
            else:
                score = 100 * solved(m["solved_by_project"], name) / TOTAL
            rows.append(row(name, m.get("provider", report["provider"]), score, m.get("effort", ""), agent, "vendor-reported"))
    return rows


def row(name: str, maker: str, score: float, effort: str, agent: str, tier: str, rank: int = 0, day: str = "") -> Row:
    require(effort in EFFORT_RANK, f"{name}: effort {effort!r}")
    return Row(
        model=full_name(name, maker), benchmark=BENCHMARK, score=fraction(score, name), source_url=PAGE,
        rank=rank + EFFORT_RANK[effort], setting=f"{effort or 'effort not stated'}, {agent or 'harness not stated'}",
        run_date=day, publisher=maker, tier=tier,
    )


def number(text: str, name: str) -> float:
    require(re.fullmatch(r"\d+(\.\d+)?", text), f"{name}: {text!r} is not a number")
    return float(text)


def solved(text: str, name: str) -> int:
    """The tasks solved, from '{v8: 72, firefox: 46}'."""
    counts = flow(text)
    require(counts.keys() == TASKS.keys(), f"{name}: solved tasks of {', '.join(counts)}")
    require(all(n.isdecimal() and int(n) <= TASKS[part] for part, n in counts.items()), f"{name}: {text} tasks solved")
    return sum(map(int, counts.values()))


# --- leaderboards.yaml: there is no YAML in the standard library --------------


def read(text: str) -> list[dict]:
    """The reports of the version, from the few forms of YAML the section has: anything else is refused.

    '    - provider: OpenAI', its other lines two further in, '      models:', then each model as
    '        - {name: GPT-7, pass_at_1: 91.4}' or with its own lines, as a report.
    """
    reports: list[dict] = []
    item: dict = {}             # what a line with only a key and a value belongs to
    for line in section(text):
        indent, body = len(line) - len(line.lstrip(" ")), line.strip()
        what = f"leaderboards.yaml: {line!r}"
        if indent == 4 and body.startswith("- "):
            item = {"models": []}
            reports.append(item)
            add(item, body[2:], REPORT, what)
        elif indent == 6 and body == "models:":
            require(reports and not reports[-1]["models"], what)
            item = {}
        elif indent == 6:
            require(reports and item is reports[-1], what)
            add(item, body, REPORT, what)
        elif indent == 8 and body.startswith("- "):
            require(reports and item is not reports[-1], what)
            item = {}
            reports[-1]["models"].append(item)
            if body.startswith("- {"):
                item.update(flow(body[2:]))
                require(item.keys() <= MODEL, what)
            else:
                add(item, body[2:], MODEL, what)
        elif indent == 10:
            require(reports and reports[-1]["models"] and item is reports[-1]["models"][-1], what)
            add(item, body, MODEL, what)
        else:
            require(False, what)
    require(reports, f"leaderboards.yaml: nothing reported for version {VERSION}")
    for r in reports:
        require("provider" in r and r["models"] and all("name" in m for m in r["models"]),
                f"leaderboards.yaml: a report without a provider, models or their names: {r}")
    return reports


def section(text: str) -> list[str]:
    """The lines of the version in the section, without empty ones and comments."""
    lines = [x.rstrip() for x in text.splitlines()]
    lines = [x for x in lines if x and not x.lstrip().startswith("#")]
    out = lines
    for head, indent in ((rf"{SECTION}:", 0), (rf" {{2}}(['\"]?){VERSION}\1:", 2)):
        starts = [i for i, x in enumerate(out) if re.fullmatch(head, x)]
        require(len(starts) == 1, f"leaderboards.yaml: {len(starts)} times {SECTION if not indent else VERSION}")
        rest = out[starts[0] + 1:]
        end = next((i for i, x in enumerate(rest) if len(x) - len(x.lstrip(" ")) <= indent), len(rest))
        out = rest[:end]
    return out


def add(item: dict, pair: str, allowed: set[str], what: str) -> None:
    m = PAIR.fullmatch(pair)
    require(m and m[1] in allowed and m[1] not in item, what)
    item[m[1]] = m[2] if m[1] == "solved_by_project" else plain(m[2])


def flow(text: str) -> dict[str, str]:
    """'{name: GPT-7, pass_at_1: 91.4}'."""
    require(re.fullmatch(r"\{[^{}]+\}", text), f"leaderboards.yaml: {text!r}")
    out: dict[str, str] = {}
    for pair in text[1:-1].split(","):
        m = PAIR.fullmatch(pair.strip())
        require(m and m[1] not in out, f"leaderboards.yaml: {text!r}")
        out[m[1]] = plain(m[2])
    return out


def plain(text: str) -> str:
    """A value in quotes or without: no lists, blocks, references or comments."""
    if m := re.fullmatch(r"'([^'\\]*)'|\"([^\"\\]*)\"", text):
        return m[1] if m[1] is not None else m[2]
    require(not re.search(r"^[-?:,\[\]{}#&*!|>'\"%@`]|: | #|:$", text), f"leaderboards.yaml: the value {text!r}")
    return text
