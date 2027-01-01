"""ParseBench, by LlamaIndex (https://github.com/run-llama/ParseBench, Apache-2.0): how well a model reads
documents. Two releases with different tests and scoring, a CSV each; they never mix.

A model is run at several efforts and its score is the best of them, often a low one. That rule gave
back all 67 scores the site had of the two releases on 2026-12-31. A row that is not verified (its outputs are
not published, the score is "as submitted") is left out: where the site had one, it stays as archived.

The file lists models by a name for readers, 'OpenAI GPT-6 Luna (Reasoning Low)'. That becomes
'GPT-6-Luna', as other sources write it, with the maker and the effort apart.
"""
from __future__ import annotations

import csv
import re

from .http import Client
from .identity import full_name
from .rows import Board, Context, Row, SourceError, require
from .store import from_csv

ID = "parsebench"
URL = "https://raw.githubusercontent.com/run-llama/ParseBench/main"
PAGE = "https://github.com/run-llama/ParseBench/blob/main"
MIN_ROWS = 50
FILES = {"parse-bench-llama-index": "leaderboard.csv", "parsebench": "leaderboard-v2.csv"}
CONTINUES = set(FILES)
BOARDS: dict[str, Board] = {}
COLUMNS = {"Provider", "Category", "Overall", "Verified"}

MODELS = {"VLM - Proprietary", "VLM - Open Weight", "Vision Models", "Open Weight"}
PRODUCTS = {"LlamaParse", "Commercial - Startup APIs", "Commercial - IDP", "Open Source - Local", "Document Parsers"}
# also listed as models, made only to read documents: the site has a few, the others are left out
PARSER = re.compile(r"ocr|pars(e|ing)|doc|mineru|chandra", re.I)

MAKER = re.compile(r"(OpenAI|Google|Amazon|Tencent|Anthropic) ")
EFFORT = re.compile(r"(?:(?:reasoning|thinking|effort) )?(none|minimal|low|medium|high|xhigh|max)", re.I)
MODE = re.compile(r"thinking|no thinking|disable thinking", re.I)


def split(provider: str, context: Context) -> tuple[str, str, str]:
    """'Anthropic Opus 5.5 (Effort High)' -> ('Claude-Opus-5.5', 'Effort High', 'Anthropic')."""
    name, _, setting = provider.strip().removesuffix(")").partition(" (")
    maker = m[1] if (m := MAKER.match(name)) else ""
    name = full_name(name.removeprefix(f"{maker} "), maker)
    name = re.sub(r"^Qwen (?=\d)", "Qwen", name).replace(" ", "-")
    # with and without thinking is one model, unless the site has one for each (then it does not know the bare name)
    if setting and not EFFORT.fullmatch(setting) and not (MODE.fullmatch(setting) and context.resolve(name)):
        name = f"{name}-{setting.replace(' ', '-')}"
    return name, setting, maker


def fetch(client: Client, context: Context) -> list[Row]:
    rows, upstream = [], []
    for benchmark, file in FILES.items():
        try:
            answer = client.get(f"{URL}/{file}", max_bytes=5_000_000)
            rows += board(answer.body, benchmark, file, context)
            upstream.append(answer.etag[:12])
        except (SourceError, ValueError, csv.Error) as e:
            context.fail(benchmark, e)
    context.upstream = " ".join(upstream)
    return rows


def board(data: bytes, benchmark: str, file: str, context: Context) -> list[Row]:
    lines = from_csv(data)
    require(lines and COLUMNS <= lines[0].keys(), f"{file} does not have the expected columns")
    rows = []
    for r in lines:
        if r["Category"] not in MODELS:
            if r["Category"] not in PRODUCTS:
                context.review(f"ParseBench's category {r['Category']!r}", "models, or document-parsing products?")
            context.drop("a document-parsing product, not a model")
            continue
        name, setting, maker = split(r["Provider"], context)
        if context.resolve(name) is None and PARSER.search(name):
            context.drop("a document-parsing model the site does not have")
            continue
        if r["Verified"] != "yes":
            context.drop("not verified: its outputs are not published")
            continue
        if not r["Overall"].strip():
            context.drop("no score")
            continue
        score = float(r["Overall"])
        require(0 <= score <= 100, f"{file}: {r['Provider']} has {score}")
        rows.append(Row(model=name, benchmark=benchmark, score=round(score / 100, 6), source_url=f"{PAGE}/{file}",
                        setting=setting, publisher=maker))
    return rows
