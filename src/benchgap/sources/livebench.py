"""LiveBench 2.0, by Abacus.AI: the newest release of its leaderboard (results CC BY 4.0, says its README).

LiveBench runs every model itself, once per suite, at its highest effort. Each of the seven suites is
a board; the overall score, their weighted mean, would only repeat them.

A release has its own folder, whose name only the page's script has: RELEASES finds the list. Only the
newest is read: suites change between releases ('the Coding suite is harder', December 2026), so scores
of two releases are never mixed. A release also leaves out older models: then, or when a suite's scores
move a lot, checks.py stops it until a person accepts it.
"""
from __future__ import annotations

import csv
import io
import re

from .http import Client
from .rows import Board, Context, Row, fraction, percentages, real_date, require

ID = "livebench"
MIN_ROWS = 200      # 266 on 2027-01-01: 38 models on seven suites
CONTINUES: set[str] = set()

PAGE = "https://livebench.ai/"
TITLE = "<title>LiveBench 2.0 "
SCRIPT = re.compile(r'src="\./(static/js/main\.\w+\.js)"')
RELEASES = re.compile(r'=\[("20\d{6}"(?:,"20\d{6}")*)\]')
SUITES = {      # column of table.csv -> (benchmark, board)
    column: (f"livebench-{column.replace('_', '-')}", Board(f"LiveBench 2.0 {label}", capability, PAGE, text, "published"))
    for column, label, capability, text in (
        ("long_agentic", "Agentic", "agentic-terminal",
         "Long-running work in a Linux sandbox: business apps extended over several turns of changing requirements,"
         " a codebase operated over simulated months, and systems and optimisation tasks. Mean task score of one run."),
        ("coding", "Coding", "coding",
         "Bug fixes from real merged pull requests on a private codebase, graded by hidden tests. Mean task score of one run."),
        ("browser", "Browser Use", "agentic-tool",
         "Multi-step tasks in working web apps, done through a real browser with screenshots. Mean task score of one run."),
        ("research", "Research", "agentic-tool",
         "Open-ended research briefs answered with a sourced report, graded against a rubric. Mean task score of one run."),
        ("design", "Design", "agentic-tool",
         "Presentations, PDFs and Word documents produced or reworked to a brief, graded by visual and structural"
         " checks of the file. Mean task score of one run."),
        ("reasoning", "Reasoning", "general",
         "Short logic, spatial, zebra-puzzle and theory-of-mind questions, each with a single correct answer."),
        ("data_analysis", "Data Analysis", "general",
         "Short questions on small tables: find runs of growth, match the columns of two tables, convert a table"
         " to another format. Each has a single correct answer."),
    )
}
BOARDS = dict(SUITES.values())
BLANK = {"", "-", "\u2014", "n/a"}      # still running, or left out on purpose
HIGHEST = "highest effort"
FALLBACK = "highest effort; an earlier model answered what its safety classifier declined, in 2 tasks"
SETTINGS = {"claude-fable-5.2": "xhigh", "claude-opus-5.6": FALLBACK, "claude-sonnet-5.6": FALLBACK}    # its notes.json


def newest(client: Client) -> str:
    """The name of the newest release's folder: '20261216'."""
    page = client.get(PAGE, max_bytes=1_000_000).text()
    require(TITLE in page, "the page is not LiveBench 2.0's any more")
    script = SCRIPT.search(page)
    require(script, "the page's script is not where it was")
    lists = set(RELEASES.findall(client.get(PAGE + script[1], max_bytes=10_000_000).text()))
    require(len(lists) == 1, f"{len(lists)} lists of releases in the page's script, not one")
    return max(re.findall(r"\d+", lists.pop()))


def fetch(client: Client, context: Context) -> list[Row]:
    release = context.upstream = newest(client)
    day = real_date(f"{release[:4]}-{release[4:6]}-{release[6:]}")
    require(day and day <= context.today, f"{release} is not the date of a release")
    table = csv.DictReader(io.StringIO(client.get(f"{PAGE}data/{release}/table.csv", max_bytes=2_000_000).text()), strict=True)
    columns = set(table.fieldnames or ())
    require({"model", *SUITES} <= columns, f"release {release} does not have the expected suites")
    for column in sorted(columns - SUITES.keys() - {"model"}):
        context.review(f"LiveBench's suite {column}", f"new in release {release}")
    rows, seen = [], set()
    for line in table:
        model = (line["model"] or "").strip()
        require(model and model not in seen, f"{model!r}: no name, or twice in the table")
        require(None not in line and None not in line.values(), f"{model}: a line that cannot be read")
        seen.add(model)
        for column, (benchmark, _) in SUITES.items():
            if line[column].strip() in BLANK:
                context.drop("no score yet, or left out on purpose")
                continue
            score = float(line[column])
            # Amazon Ergo's: what it cannot do for want of an input says nothing of its other scores
            blind = column == "browser" and score == 0
            rows.append(Row(model=model, benchmark=benchmark, score=fraction(score, f"{model} on {column}"), source_url=PAGE,
                            setting=SETTINGS.get(model, HIGHEST), run_date=day,
                            held="0 on every browser task: a model that cannot see screenshots?" if blind else ""))
    return percentages(rows)
