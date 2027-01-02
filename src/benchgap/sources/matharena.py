"""MathArena, by SRI Lab (ETH Zurich) and INSAIT: the score tables of matharena.ai, one for each competition.

The tables state no licence. They are the means of the attempts that MathArena publishes as datasets on
Hugging Face ("Outputs"), and those do: CC BY-NC-SA 4.0 (AIME, HMMT, Apex) or CC BY-SA 4.0 (the monthly arXiv
sets). A table is read only while the site links it to its dataset and that has one of these licences. On
2027-01-01 the means of the attempts gave back 322 of 340 scores, and the other 18 within 2.5 pp: some
attempts are missing there or repeated. Only DeepSeek V4.1 Flash 1214 was not in the datasets yet.

AIME 2026 continues the site's board: 5 of the 6 common scores were within 1 pp, and one of those cites MathArena.
The sixth, GLM-5.2, is from its maker's model card (99.2%, here 91.7% of 60 attempts). On HMMT February 2026
only 4 of 6 were (Kimi K2.6 and GLM-5.1 are from model cards), and on Apex and its shortlist there was nothing
to compare, so these are boards of their own. So are the arXiv sets: every month has other problems.

Left out: scores that are partly estimated (item response theory), runs in another harness, SmallMath (most
models at low effort only), the averages over several competitions, older competitions, ArXivLean (ten or eleven
of the site's models), and November's sets, whose attempts the site does not link yet. Claude Opus 5.6 refused
about half of the attempts in October, which count as wrong: held.
"""
from __future__ import annotations

import html
import re

from .http import Client
from .identity import EFFORT_RANK
from .rows import Board, Context, Row, SourceError, fraction, percentages, require

ID = "matharena"
SITE = "https://matharena.ai"
HUB = "https://huggingface.co/api/datasets?author=MathArena&search=_outputs&limit=500&full=true"
MIN_ROWS = 290
LICENCES = {"license:cc-by-nc-sa-4.0", "license:cc-by-sa-4.0"}


def _board(label: str, key: str, description: str) -> Board:
    return Board(f"{label} (MathArena)", "math", f"{SITE}/?comp={key}", description, "published")


def _month(key: str, name: str, problems: int) -> tuple[str, int, Board]:
    """The two sets of a month: final answers ('arxiv') and false statements ('arxiv_false')."""
    number = {"june": "06", "august": "08", "september": "09", "october": "10"}[name]
    when = f"{name.title()} 2026"
    if key == "arxiv":
        return f"matharena-arxivmath-2026-{number}", problems, _board(
            f"ArXivMath {when}", f"{key}--{name}",
            f"{problems} research-level math problems with a final answer, taken from arXiv papers of {when}."
            " MathArena's own runs; the score is the share of correct answers.")
    return f"matharena-brokenarxiv-2026-{number}", problems, _board(
        f"BrokenArXiv {when}", f"{key}--{name}",
        f"{problems} plausible but false statements from arXiv papers of {when} that a model is asked to prove."
        " MathArena's own runs, graded by a judge model; full credit for saying that the statement is false.")


# the site's competition -> (benchmark, problems, board if it is new)
COMPETITIONS: dict[str, tuple[str, int, Board | None]] = {
    "aime--aime_2026": ("aime2026", 30, None),
    "hmmt--hmmt_feb_2026": ("matharena-hmmt-feb-2026", 33, _board(
        "HMMT February 2026", "hmmt--hmmt_feb_2026",
        "33 problems of the Harvard-MIT Mathematics Tournament of February 2026. MathArena's own runs, every model"
        " two or four times on each problem.")),
    "apex--apex_2025": ("matharena-apex", 12, _board(
        "Apex", "apex--apex_2025",
        "12 very hard problems of 2025 competitions, chosen because the best models of that time failed on them."
        " MathArena's own runs, every model eight or sixteen times on each problem.")),
    "apex--shortlist_2025": ("matharena-apex-shortlist", 47, _board(
        "Apex Shortlist", "apex--shortlist_2025",
        "47 problems of 2025 competitions on which at least one of two strong models of that time made a mistake."
        " MathArena's own runs, every model at least four times on each problem.")),
    **{f"{key}--{name}": _month(key, name, n) for key, name, n in (
        ("arxiv", "june", 48), ("arxiv", "august", 57), ("arxiv", "september", 53), ("arxiv", "october", 47),
        ("arxiv_false", "june", 54), ("arxiv_false", "august", 56), ("arxiv_false", "september", 53),
        ("arxiv_false", "october", 54))},
}
CONTINUES = {"aime2026"}
BOARDS = {benchmark: board for benchmark, _, board in COMPETITIONS.values() if board}
LEFT_OUT = ("smallmath--", "overall--")

LOW = {"off", "none", "minimal", "low"}
MAX_REFUSED = 5         # percent of the attempts
CARD = re.compile(r'<div class="competition-card[ "].*?(?=<div class="competition-card[ "]|\Z)', re.S)
TABLE_ROW = re.compile(r'<tr class="model-row".*?</tr>', re.S)
NAME = re.compile(r'class="model-link"[^>]*>\s*([^<]+?)\s*<')
MAKER = re.compile(r'<td class="left-row">\s*([^<]*?)\s*</td>')
SCORE = re.compile(r'metric-bar-cell--accuracy[^>]*data-predicted="no">\s*<span class="metric-bar-value">'
                   r'\s*<span[^>]*>\s*([\d.]+)%')
REFUSED = re.compile(r'"refused": "([\d.]+)%"')
SETTING = re.compile(r"(.+?) \(([^()]+)\)")


def fetch(client: Client, context: Context) -> list[Row]:
    page = client.get(f"{SITE}/competitions", max_bytes=5_000_000).text()
    links = ((re.search(r'href="/\?comp=([^"]+)"', card), card) for card in CARD.findall(page))
    cards = {m[1]: card for m, card in links if m}
    require(cards, "no competitions on its page")
    context.gone({COMPETITIONS[c][0]: "no longer on matharena.ai" for c in COMPETITIONS.keys() - cards.keys()})
    licences = {d["id"]: {t for t in d["tags"] if t.startswith("license:")} for d in client.get(HUB).json()}
    for key, card in cards.items():
        if key not in COMPETITIONS and not key.startswith(LEFT_OUT) and outputs(card) and ">Deprecated<" not in card:
            context.review(f"MathArena's competition {key}", "a new set: does it have ten of the site's models?")
    rows = []
    for key, (benchmark, problems, _) in COMPETITIONS.items():
        if key not in cards:
            continue
        try:
            dataset = outputs(cards[key])
            require(dataset, "no link to its outputs, whose licence covers the scores")
            licence = licences.get(dataset, set())
            require(licence and licence <= LICENCES, f"{dataset}: licence {', '.join(sorted(licence)) or 'not stated'}")
            require(re.search(rf"\b{problems} problems\b", cards[key]), f"not its {problems} problems any more")
            rows += table(client, key, benchmark, context)
        except (SourceError, KeyError, TypeError, ValueError) as e:
            context.fail(benchmark, e)
    return rows


def outputs(card: str) -> str:
    """The dataset with the attempts behind a table, 'MathArena/aime_2026_outputs', or ''."""
    m = re.search(r'href="https://huggingface\.co/datasets/(MathArena/[\w.-]+_outputs)"', card)
    return m[1] if m else ""


def table(client: Client, key: str, benchmark: str, context: Context) -> list[Row]:
    text = client.get(f"{SITE}/competition_tables/{key}", max_bytes=20_000_000).json()["table"]
    lines = TABLE_ROW.findall(text)
    require(lines and len(lines) == text.count("data-config="), "a table that cannot be read")
    require(">Accuracy (± 95% CI)</th>" in text, "the table has no accuracy")
    rows = []
    for line in lines:
        full = html.unescape(NAME.search(line)[1])
        if 'data-predicted="yes"' in line:
            context.drop("partly estimated: not run on all problems")
            continue
        score = SCORE.search(line)
        require(score, f"{full}: no score that can be read")
        model, setting = split(full)
        if "," in setting:
            context.drop("in another harness")
            continue
        refused = REFUSED.search(html.unescape(line))
        rows.append(Row(
            # with its effort if that name is known, else without
            model=full if context.resolve(full) else model, benchmark=benchmark, score=fraction(float(score[1]), full),
            source_url=f"{SITE}/?comp={key}", rank=EFFORT_RANK.get(setting.lower(), EFFORT_RANK[""]), setting=setting,
            publisher=MAKER.search(line)[1],
            # a held run counts only if the model has no other one
            held="only run at low effort so far" if setting.lower() in LOW
            else f"refused {refused[1]}% of the attempts" if refused and float(refused[1]) > MAX_REFUSED else "",
        ))
    return percentages(rows)


def split(full: str) -> tuple[str, str]:
    """'GPT-5.5 (xhigh)' -> ('GPT-5.5', 'xhigh')."""
    m = SETTING.fullmatch(full)
    return (m[1], m[2]) if m else (full, "")
