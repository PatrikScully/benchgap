"""ExtractBench and ExtractBench Pro, by LlamaIndex (https://github.com/run-llama/ExtractBench, Apache-2.0):
fill a JSON schema from a document. Two sets of documents with a metric each, a CSV each; they never mix.

Pro is scored as its own page ranks it, by the share of perfect documents within 30 minutes. That gave
back 10 of the 12 scores the site had on 2026-12-31; the other two, GPT-6 Astra and GPT-6.1 Sol, were
rescored by the owner on 2026-12-30, each by one document.

Most models run in an agent of their maker ('Codex (GPT-6 Sol)'), others answer in one call, each
mostly at a single effort. A model's score is its best run. Left out: extraction products, also those
built on a named model (KYNEX), FP8 builds, and what the owner keeps out of its ranking.
"""
from __future__ import annotations

import re

from .http import Client
from .identity import full_name
from .rows import Board, Context, Row, percentages, require
from .store import from_csv
from .upstream import csv_boards

ID = "extractbench"
URL = "https://raw.githubusercontent.com/run-llama/ExtractBench/main"
PAGE = "https://github.com/run-llama/ExtractBench/blob/main"
MIN_ROWS = 35
PRO, FIRST = "extractbench-pro", "extractbench"
FILES = {PRO: "leaderboard-pro.csv", FIRST: "leaderboard.csv"}
CONTINUES = {PRO}
BOARDS = {FIRST: Board(
    "ExtractBench", "vision", f"{PAGE}/docs/extractbench.md",
    "Filling a JSON schema from a business document: 370 documents, 4,869 pages. The score is the F1 of the"
    " extracted values, averaged over the documents. Most models run in their maker's coding agent, others"
    " answer in one call.", "published")}

COLUMNS = {"Provider", "Category", "Pipeline", "Reasoning", "include_in_rankings"}
PERFECT = "Perfect_Documents@30m"       # not @3h, which the site's scores do not follow
PRO_DOCUMENTS = 100
SPLITS = {"Short": 252, "Medium": 98, "Long": 20}       # the documents of version 1.2

MODELS = {"Coding Agents", "Commercial VLM", "OSS"}
PRODUCTS = {"Specialized APIs", "LlamaExtract"}
EXTRACTOR = re.compile(r"NuExtract|Lift ")      # open models made only to extract
# 'Codex (GPT-6 Sol)' in one file, 'Codex GPT-6 Astra' in the other
AGENT = re.compile(r"(Claude Code|Codex|Gemini CLI|Antigravity CLI|CodeBuddy Code|Muse Code) (?:\((.+)\)|([^()]+))")
BUILT_ON = re.compile(r"KYNEX ")
MAKER = re.compile(r"(OpenAI|Google|Tencent) ")


def split(provider: str, effort: str) -> tuple[str, str, str]:
    """'Gemini CLI (Gemini 4 Argon Medium)', 'medium' -> ('Gemini 4 Argon', 'Gemini CLI', '')."""
    name, agent = provider.strip(), ""
    if m := AGENT.fullmatch(name):
        agent, name = m[1], m[2] or m[3]
        if effort and name.lower().endswith(f" {effort}"):
            name = name[:-len(effort) - 1]
    maker = m[1] if (m := MAKER.match(name)) else ""
    name = name.removeprefix(f"{maker} ")
    if re.match(r"(Opus|Sonnet|Haiku|Fable|Mythos) ", name):
        maker = "Anthropic"
    elif name.startswith("Ember "):
        maker, name = "Meta", f"Muse {name}"
    return full_name(name, maker), agent, maker


def percent(r: dict, column: str) -> float:
    score = float(r[column])
    require(0 <= score <= 100, f"{r['Provider']}: {column} is {score}")
    return score


def pro(r: dict) -> float:
    score, n = percent(r, PERFECT), int(r["Documents"])
    require(n == PRO_DOCUMENTS, f"{r['Provider']}: {n} documents, not {PRO_DOCUMENTS}: another version of the benchmark")
    require(abs(score - round(score)) < 0.01, f"{r['Provider']}: {score}% of {n} documents is not a whole number of them")
    return score


def first(r: dict) -> float:
    score = percent(r, "Overall")
    mean = sum(percent(r, s) * n for s, n in SPLITS.items()) / sum(SPLITS.values())
    require(abs(score - mean) < 0.02, f"{r['Provider']}: {score} is not the mean over the documents of version 1.2, {mean:.2f}")
    return score


def fetch(client: Client, context: Context) -> list[Row]:
    return csv_boards(client, context, URL, FILES, board)


def board(data: bytes, benchmark: str, file: str, context: Context) -> list[Row]:
    lines = from_csv(data)
    columns = COLUMNS | ({"Challenge", "Documents", PERFECT} if benchmark == PRO else {"Overall", *SPLITS})
    require(lines and columns <= lines[0].keys(), f"{file} does not have the expected columns")
    if benchmark == PRO:    # the other lines are its six parts
        lines = [r for r in lines if r["Challenge"] == "all"]
    rows = []
    for r in lines:
        provider, effort = r["Provider"], r["Reasoning"].strip().lower()
        if r["Category"] not in MODELS:
            if r["Category"] not in PRODUCTS:
                context.review(f"ExtractBench's category {r['Category']!r}", "models, or extraction products?")
            context.drop("an extraction product, not a model")
            continue
        if EXTRACTOR.match(provider) or BUILT_ON.match(provider):
            context.drop("an extraction product, not a model")
            continue
        require(r["include_in_rankings"] in ("true", "false"), f"{provider}: include_in_rankings is {r['include_in_rankings']!r}")
        if r["include_in_rankings"] == "false":
            context.drop("kept out of the owner's ranking")
            continue
        if "_fp8" in r["Pipeline"]:
            context.drop("an FP8 build, not the model itself")
            continue
        name, agent, maker = split(provider, effort)
        if r["Category"] == "Coding Agents" and not agent:
            context.review(f"ExtractBench's agent {provider!r}", "a model in an agent, or a product built on one?")
            context.drop("in an agent nobody has looked at")
            continue
        score = pro(r) if benchmark == PRO else first(r)
        rows.append(Row(model=name, benchmark=benchmark, score=round(score / 100, 6), source_url=f"{PAGE}/{file}",
                        setting=", ".join(filter(None, (f"reasoning {effort}" if effort else "", agent or "one call"))),
                        publisher=maker))
    return percentages(rows, f"{file}: the scores")
