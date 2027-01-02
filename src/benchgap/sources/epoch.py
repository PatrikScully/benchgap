"""Epoch AI's own runs (https://epoch.ai/benchmarks, CC BY 4.0), all in one zip, updated daily.

A model is run at several efforts and sometimes more than once: its score is the one
at the highest effort (RANK), and of two at the same effort the higher. That rule gives
back 482 of the 491 scores the site had of these boards on 2026-12-31; of the other
nine, six were OpenAI's own numbers and three older runs.

Never read: the *_external.csv files (other people's results, four of them Artificial
Analysis's) and epoch_capabilities_index/ (made from them).
"""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import replace

from .boards import found
from .http import Client
from .identity import EFFORT_RANK, EFFORTS, model_key, split_effort
from .rows import Board, Context, Known, Row, SourceError, order, require
from .store import from_csv

ID = "epoch"
URL = "https://epoch.ai/data/benchmark_data.zip"
PAGE = "https://epoch.ai/benchmarks"
MIN_ROWS = 900
SCORE = "Best score (across scorers)"   # a fraction; mean_score is centipawns in one file
COLUMNS = {"Model version", SCORE, "Release date", "Organization", "Started at", "id"}

# the site's benchmarks these files continue: file -> (benchmark, page)
CONTINUED = {
    "chess_puzzles.csv": ("chesspuzzles", "chess-puzzles"),
    "mystery_game_puzzles.csv": ("mystery-game-puzzles", "mystery-game-puzzles"),
    "frontiermath_tiers_1_3_v2.csv": ("frontiermathv2tiers13", "frontiermath-tiers-1-3-v2"),
    "frontiermath_tier_4_v2.csv": ("frontiermathv2tier4", "frontiermath-tier-4-v2"),
    "furniture_assembly.csv": ("furniture-assembly", "furniture-assembly"),
    "mirrorcode.csv": ("mirrorcode", "mirrorcode"),
    "ebr_bench.csv": ("ebr-bench", "ebr-bench"),
    "spireclimb.csv": ("spireclimb", "spireclimb"),
}
CONTINUES = {name for name, _ in CONTINUED.values()}
# its runs of benchmarks that the site has from others: another protocol, so boards of their own
NEW = {
    "gpqa_diamond.csv": ("epoch-gpqa-diamond", Board(
        "GPQA Diamond (Epoch AI)", "knowledge", f"{PAGE}/gpqa-diamond",
        "Epoch AI's own run of GPQA Diamond: 198 graduate-level multiple-choice questions in biology, chemistry"
        " and physics. Random guessing scores 25%.", "epoch-ai")),
    "simpleqa_verified.csv": ("epoch-simpleqa-verified", Board(
        "SimpleQA Verified (Epoch AI)", "knowledge", f"{PAGE}/simple-qa-verified",
        "Share of 1,000 short factual questions answered correctly in Epoch AI's run of SimpleQA Verified. Models"
        " are told to give a best guess instead of declining to answer.", "epoch-ai")),
    "otis_mock_aime_2024_2025.csv": ("epoch-otis-mock-aime", Board(
        "OTIS Mock AIME 2024-2025 (Epoch AI)", "math", f"{PAGE}/otis-mock-aime-2024-2025",
        "45 competition problems from three OTIS mock AIME exams, run by Epoch AI. An unofficial exam, not the"
        " AIME itself.", "epoch-ai")),
    "frontiermath_erdos.csv": ("epoch-frontiermath-erdos", Board(
        "FrontierMath Erdős (Epoch AI)", "math", f"{PAGE}/frontiermath-erdos",
        "68 Erdős problems that were open in August 2026. One attempt per problem, with a budget of $300 and"
        " 72 hours.", "epoch-ai")),
}
BOARDS = dict(NEW.values())
LEFT_OUT = {
    "swe_bench_verified.csv",               # last run in June 2026, and from two versions of its scaffold
    "math_level_5.csv",                     # last run in October 2025
    "precision_chess.csv",                  # measured in centipawns
    "frontiermath.csv", "frontiermath_tier_4.csv",                      # superseded by v2
    "spireclimb_sts1_a20_heart.csv", "spireclimb_sts2_a10.csv",         # the two halves of spireclimb
    "benchmark_metadata.csv", "model_metadata.csv",                     # not scores
}

WORSE = 0.05        # a run at the highest effort that is this much below one at a lower effort is reported
# a thinking budget (59K tokens) is between minimal and low: 1.59. Runs that do not say are lowest
RANK = {**EFFORT_RANK, "": 0, "unknown": 0}
LOW = {"none", "minimal", "low"}
PLAIN = {"Qwen3-32B_none"}      # its plain mode is a model of its own on the site
RAN_AT = {"gemma-4-31B-it-self-hosted": "high"}    # not in its name, but Epoch says it was thinking


def rank(effort: str) -> float:
    return 1 + int(effort[:-1]) / 100 if effort.endswith("K") else RANK[effort]


def table(archive: zipfile.ZipFile, name: str) -> list[dict]:
    """A file of the archive, by its exact name."""
    require(not name.endswith("_external.csv") and "/" not in name, f"{name} is never read")
    try:
        return from_csv(archive.read(name))
    except KeyError:
        raise SourceError(f"{name} is not in the archive") from None


def found_name(file: str) -> str:
    """The benchmark of a file nobody has described: 'new_bench.csv' -> 'epoch-new-bench'."""
    return f"epoch-{file.removesuffix('.csv').replace('_', '-')}"


def new_boards(files: set[str], metadata: list[dict], context: Context) -> dict[str, tuple[str, str]]:
    """Own-run files nobody has looked at yet: file -> (benchmark, page), those that are plain fractions.

    One that was taken before and is superseded now is still read: fetch() closes it.
    """
    out = {}
    have = {r.benchmark for r in context.last_good}
    meta = {m["source_file"]: m for m in metadata if m["source_file"]}
    for name in sorted(files - CONTINUED.keys() - NEW.keys() - LEFT_OUT):
        m, benchmark = meta.get(name), found_name(name)
        why = ("not in its benchmark_metadata.csv: what does it measure?" if m is None
               else f"score {m['score_column']!r}, scale {m['scale']}" if m["score_column"] != SCORE or m["scale"] != "1.0"
               else f"superseded by {m['superseded_by']}" if m["superseded_by"] and benchmark not in have else "")
        if why and benchmark in have:
            context.fail(benchmark, why)
        elif why:
            context.review(f"Epoch's file {name}", why)
        else:
            label = m["benchmark"].removesuffix("-Private")
            context.boards[benchmark] = found(f"{label} (Epoch AI)", PAGE, "epoch-ai", "Epoch AI")
            out[name] = (benchmark, PAGE)
    return out


PRO = re.compile(rf"_pro({EFFORTS}|unknown)$")      # 'gpt-6-astra_promax': a pro mode at an effort


def fetch(client: Client, context: Context) -> list[Row]:
    answer = client.get(URL, max_bytes=30_000_000)
    context.upstream = answer.etag
    try:
        archive = zipfile.ZipFile(io.BytesIO(answer.body))
    except zipfile.BadZipFile as e:
        raise SourceError(f"{URL}: {e}") from e
    require(sum(i.file_size for i in archive.infolist()) < 200_000_000, f"{URL}: too large unpacked")

    metadata = table(archive, "benchmark_metadata.csv")
    own = {n for n in archive.namelist() if n.endswith(".csv") and not n.endswith("_external.csv") and "/" not in n}
    files = {**{f: (b, f"{PAGE}/{page}") for f, (b, page) in CONTINUED.items()},
             **{f: (b, board.url) for f, (b, board) in NEW.items()},
             **new_boards(own, metadata, context)}
    for m in metadata:
        if m["source_file"] in files and m["superseded_by"]:
            context.close(files[m["source_file"]][0], f"superseded by {m['superseded_by']}")
    # a board it had, of which neither the file nor its description is there any more
    have, told = {r.benchmark for r in context.last_good}, {m["source_file"] for m in metadata}
    there = own | told
    file_gone = {b for f, (b, _) in files.items() if f not in there}
    not_found_again = have - {b for b, _ in files.values()} - {found_name(f) for f in there}
    left = have & file_gone | not_found_again
    context.gone(dict.fromkeys(left, "no longer in Epoch AI's archive"))

    # its names for models: 'Kimi K3.2 Flash', without the '(max)' or '(Apr 2026)' some have
    about = {m["model_version"]: Known(m["model_version"], re.sub(r" \(.*", "", m["model_group"]), m["date"], m["organization"])
             for m in table(archive, "model_metadata.csv")}
    context.models = list({split_effort(k.model)[0]: k for k in about.values()}.values())
    rows = []
    for name, (benchmark, page) in files.items():
        if benchmark in left:
            continue
        try:
            rows += board(archive, name, benchmark, page, about, context)
        except (SourceError, KeyError, ValueError, UnicodeDecodeError) as e:
            context.fail(benchmark, e)
    report_worse(rows, context)
    return hold_low(rows, context)


def report_worse(rows: list[Row], context: Context) -> None:
    """Put before a person the models whose score, the one at the highest effort, is far below another of their runs."""
    runs: dict[tuple[str, str], list[Row]] = {}
    for r in rows:
        runs.setdefault((split_effort(r.model)[0], r.benchmark), []).append(r)
    for (model, benchmark), rs in sorted(runs.items()):
        used, top = max(rs, key=order), max(rs, key=lambda r: r.score)
        if top.score - used.score > WORSE:
            context.review(f"{model} on {benchmark}", f"{used.score:.1%} at {used.setting or 'no stated'} effort is used,"
                                                      f" {top.score:.1%} at {top.setting or 'no stated'}: a bad run?")


def hold_low(rows: list[Row], context: Context) -> list[Row]:
    """Hold a model that a board has at low effort only: that is not yet its score."""
    efforts: dict[tuple[str, str], set[str]] = {}
    board = lambda r: (context.resolve(r.model) or model_key(r.model), r.benchmark)  # noqa: E731
    for r in rows:
        efforts.setdefault(board(r), set()).add(r.setting)
    return [replace(r, held="only run at low effort so far") if efforts[board(r)] <= LOW and r.model not in PLAIN
            and board(r) not in context.baseline else r for r in rows]


def board(archive: zipfile.ZipFile, name: str, benchmark: str, page: str, about: dict[str, Known],
          context: Context) -> list[Row]:
    lines = table(archive, name)
    require(lines and COLUMNS <= lines[0].keys(), f"{name} does not have the expected columns")
    rows = []
    for r in lines:
        model = r["Model version"].strip()
        if PRO.search(model):
            context.drop("a pro mode, not the model itself")
            continue
        if not r[SCORE].strip():
            context.drop("no score")
            continue
        score = float(r[SCORE])
        require(0 <= score <= 1, f"{name}: {model} has {score}")
        bare, effort = split_effort(model)
        known = about.get(model, Known(model))
        rows.append(Row(
            model=model, benchmark=benchmark, score=score, source_url=page,
            rank=rank(RAN_AT.get(bare, effort)), setting=effort, run_date=r["Started at"][:10],
            name=known.name, release=r["Release date"] or known.release, publisher=r["Organization"] or known.publisher,
        ))
    return rows
