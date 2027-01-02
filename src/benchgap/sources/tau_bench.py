"""τ-bench's leaderboard, from Sierra's repository (MIT): a manifest, and one JSON file per submission.

One new board: banking_knowledge, the domain every recent run has. A model plays a bank's support agent,
has to find the policy among 698 documents and uses tools; 97 tasks, four times each. The score is pass^1,
the mean share of solved tasks. The other domains (airline, retail, telecom) have few runs here.

It continues neither 'tau2-bench' nor 'tau3-bench' of the site, which hold what makers and others published
of several domains and set-ups, nor Artificial Analysis's own run of the banking tasks.

Only what can be compared is taken: 'standard' submissions (the benchmark's own agent, tools and user),
graded by version 1.0.1 (its notes say that banking scores from before are not comparable), with the retrieval
setting 'alltools' (keyword and embedding search and a shell). Sierra chose that one to compare models, and
it matters: on 2027-01-01 it had 21 of the 26 models, all since May 2026 among them. The other five ran with
one kind of search only, GLM-5 as an FP8 build at that.

The files name a person to contact: that is never read.
"""
from __future__ import annotations

import re

from .http import Client
from .identity import EFFORT_RANK
from .rows import Board, Context, Row, SourceError, fraction, percentages, reason, require

ID = "tau-bench"
MIN_ROWS = 18
BENCHMARK = "tau-banking-knowledge"
CONTINUES: set[str] = set()
BOARDS = {BENCHMARK: Board(
    "τ-bench Banking (Sierra)", "agentic-tool", "https://taubench.com/",
    "Share of 97 support tasks at a made-up bank that a model solves, averaged over four tries: it talks to a simulated"
    " customer, finds the rules among some 700 documents and uses the bank's tools. Only runs with the same search tools"
    " (AllTools) in the benchmark's own agent, by Sierra, its owner. Another test than τ²-bench and τ³-bench on this"
    " site, which mix other domains and set-ups: the scores cannot be compared.", "published")}

REPO = "https://github.com/sierra-research/tau2-bench"
FOLDER = "web/leaderboard/public/submissions"
FILES = f"https://raw.githubusercontent.com/sierra-research/tau2-bench/HEAD/{FOLDER}"
MAX_BYTES = 1_000_000   # of one file: they have some 2 KB
MAX_RUNS = 200          # one request each, a second apart; there were 35
DOMAIN = "banking_knowledge"
RETRIEVAL = "alltools"
VERSION = "1.0.1"
OLDER = {"0.2.1-dev"}
USER = "gpt-5.2"        # the model that plays the customer
OWNER = "Sierra"


def fetch(client: Client, context: Context) -> list[Row]:
    answer = client.get(f"{FILES}/manifest.json", max_bytes=MAX_BYTES)
    context.upstream = answer.etag
    try:
        names = answer.json()["submissions"]    # its other lists are voice agents and τ-bench 1
        require(isinstance(names, list) and all(isinstance(n, str) and re.fullmatch(r"\w[\w.-]*", n) for n in names),
                "manifest.json: not a list of folders")
    except (KeyError, TypeError, ValueError) as e:
        raise SourceError(f"manifest.json: {reason(e)}") from e
    require(len(names) <= MAX_RUNS, f"manifest.json: {len(names)} submissions, more than {MAX_RUNS}")
    rows = []
    for name in dict.fromkeys(names):
        run = client.get(f"{FILES}/{name}/submission.json", max_bytes=MAX_BYTES)
        try:
            row = read(run.json(), name, context)
        except (AttributeError, KeyError, TypeError, ValueError) as e:
            raise SourceError(f"{name}: {reason(e)}") from e
        if row:
            rows.append(row)
    return percentages(rows) if rows else rows


def read(run: dict, name: str, context: Context) -> Row | None:
    """A submission's score, or None: then the reason is counted."""
    result = run["results"].get(DOMAIN)
    if not result or result["pass_1"] is None:
        return context.drop("without the banking domain")
    if run.get("submission_type", "standard") != "standard":     # the schema's default
        return context.drop("a system of its own, not the benchmark's agent")
    how = run.get("methodology") or {}
    version, checked = how.get("tau2_bench_version"), how.get("verification") or {}
    if version != VERSION:
        if version not in OLDER:
            context.review(f"τ-bench {version}", "a new version: are its banking scores comparable with 1.0.1?")
        return context.drop("graded by another version")
    if how.get("user_simulator") != USER or checked.get("modified_prompts") or checked.get("omitted_questions"):
        return context.drop("with another user, other prompts or not all tasks")
    if result.get("retrieval_config") != RETRIEVAL:
        return context.drop("with other search tools")
    effort = run.get("reasoning_effort") or ""
    if effort == "none":
        return context.drop("without reasoning")
    score, about = result["pass_1"], run.get("model_release") or {}
    return Row(
        model=run["model_name"], benchmark=BENCHMARK, score=fraction(score, name),
        source_url=f"{REPO}/tree/main/{FOLDER}/{name}",
        rank=EFFORT_RANK.get(effort, EFFORT_RANK[""]),      # 'enabled' says no more than nothing
        setting=f"{effort or 'effort not stated'}, AllTools retrieval",
        run_date=how.get("evaluation_date") or run["submission_date"],
        release=about.get("release_date") or "", publisher=run["model_organization"],
        tier="" if run["submitting_organization"] == OWNER else "vendor-reported",
    )
