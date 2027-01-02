"""MMMU-Pro, by the MMMU team: the data file of its leaderboard.

The website's README puts "this work", the website, under CC BY-SA 4.0. The data file is in its
repository; nothing is said of the scores alone.

Most scores are not the team's own: the page marks them "results provided by the authors", and the
newer ones are copied from the makers' announcements. The others are runs of the team.

The score is the overall one, the mean of the standard and the vision-only questions. Left out are rows
with only one of the two halves (OpenAI's models since GPT-6 have the vision one).

Tools are told only in a model's name. The runs without them continue mmmu-pro, those with them
mmmu-pro-python (7 of 7 scores the same on 2026-12-31). OpenAI and Anthropic report both, so a row of
theirs that does not say which is held: 'GPT-5.1 Thinking' is OpenAI's score with Python, 'Claude Sonnet
4.5' is higher than its row 'w/o tools', and 'Claude Opus 4.5' is higher than the site's score.
On mmmu-pro 16 of 18 scores were the same on 2026-12-31. The site had Claude Opus 4.6 with tools, and
for Gemini 3.1 Pro 83.9, where Google's own model card has 80.5, as here.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from .http import Client
from .rows import Context, Row, fraction, percentages, require

ID = "mmmu"
MIN_ROWS = 70
PLAIN, TOOLS = "mmmu-pro", "mmmu-pro-python"
CONTINUES = {PLAIN, TOOLS}
BOARDS = {}

URL = "https://raw.githubusercontent.com/MMMU-Benchmark/mmmu-benchmark.github.io/HEAD/leaderboard_data.json"
PAGE = "https://mmmu-benchmark.github.io/#leaderboard"
NAME = re.compile(r"(.+?)(?: (w/o tools|w/ tools|w/ Python))?")
NOT_MODELS = {"human_expert", "random_frequent"}
BOTH = {"openai.com", "www.anthropic.com"}      # makers that report scores with and without tools
CHECKED = {"GPT-5 w/ thinking", "GPT-5 w/o thinking", "o3"}      # OpenAI's page on GPT-5 names no tools for these


def fetch(client: Client, context: Context) -> list[Row]:
    answer = client.get(URL, max_bytes=5_000_000)
    context.upstream = answer.etag
    rows = []
    for r in answer.json()["leaderboardData"]:
        info, pro = r["info"], r.get("pro")
        if info["type"] in NOT_MODELS or not pro:
            continue
        full = info["name"].strip()
        if pro.get("overall", "-") == "-":
            context.drop("only the vision or the standard half of MMMU-Pro")
            continue
        score = float(pro["overall"])
        share = fraction(score, full)
        if "vision" in pro and "original" in pro:
            mean = (float(pro["vision"]) + float(pro["original"])) / 2
            require(abs(score - mean) < 0.2, f"{full}: {score} is not the mean of its two halves, {mean:.2f}")
        by, model, tools = pro.get("source"), *NAME.fullmatch(full).groups()
        require(by in (None, "author"), f"{full}: reported by {by!r}")
        unclear = by and not tools and full not in CHECKED and urlsplit(info.get("link", "")).hostname in BOTH
        rows.append(Row(
            model=model, benchmark=TOOLS if tools and tools != "w/o tools" else PLAIN, score=share,
            source_url=PAGE, setting=tools or "", tier="vendor-reported" if by else "independent",
            held="does not say if tools were used" if unclear else "",
        ))
    return percentages(rows)
