"""The scores that model makers publish for their own models on Hugging Face, as structured
records (the .eval_results folder of a model's repository), never read out of a README.

A record counts only if the maker itself published it: it is merged into the model's
repository (an open pull request can be anybody's), the repository belongs to one of MAKERS
and has an open licence (LICENCES), and the record cites the maker's own pages or none.
One that cites a leaderboard or another tester is that tester's score, not the maker's.

A board is read only if makers' scores on it can be relied on. Compared on 2027-01-01, within 1 pp:

- the records of TASKS, under any licence, with the site's scores: 28 of 28. Most of those were
  the makers' own too, so this shows that the same thing is read, not that it is right;
- makers' scores with those of other testers (the benchmark's owner, Epoch AI, Vals AI): 6 of 6
  on AIME 2026 and HMMT. MMMU-Pro and SWE-bench Multilingual have none to compare with.

Left out, because other testers find something else: GPQA Diamond (6 of 16 the same), SWE-bench
Verified (1 of 9), SWE-bench Pro (0 of 3), DeepSWE (0 of 1), HLE with tools (0 of 1), Terminal-Bench
2.0 (0 of 3) and 2.1 (0 of 2). Left out, because fewer than five scores can be compared with the
site's or too many differ: Claw-Eval, APEX-Agents, Toolathlon-Verified, IFBench, MMLU-Pro,
ScreenSpot-Pro, Terminal-Bench 4.0; and plain HLE, whose records do not say if tools were used.

One request for each of MAKERS, 47 a day, and never more than MAX_REQUESTS (the client may try
each up to 4 times). Hugging Face allows 500 in 5 minutes to an address, which others may
share: see pause() and models().
"""
from __future__ import annotations

import re
import time
from dataclasses import replace
from typing import Optional
from urllib.parse import quote, urlsplit

from .http import Client, Response
from .rows import AA_MARK, Board, Context, Known, Row, SourceError, require

ID = "huggingface-makers"
HUB = "https://huggingface.co"
API = f"{HUB}/api/models?author={{}}&filter=eval-results&limit=200&expand[]=evalResults&expand[]=tags"
MIN_ROWS = 20
MAX_REQUESTS = 60
WINDOW = 300            # seconds: how long Hugging Face counts requests
MIN_LEFT = 5            # requests left in the window, below which to wait for the next one
CONTINUES: set[str] = set()     # only fills gaps
BOARDS: dict[str, Board] = {}

LICENCES = {"license:apache-2.0", "license:mit", "license:cc-by-4.0"}
# organisation on Hugging Face -> the maker, as aliases/shared.json knows it
MAKERS = {
    "Aleph-Alpha": "Aleph Alpha", "allenai": "Ai2", "arcee-ai": "Arcee AI", "baidu": "Baidu", "ByteDance-Seed": "ByteDance",
    "CohereLabs": "Cohere", "deepseek-ai": "DeepSeek", "dots-studio": "dots studio", "facebook": "Meta", "google": "Google",
    "Hcompany": "H Company", "ibm-granite": "IBM", "inceptionai": "Inception", "inceptionlabs": "Inception Labs",
    "inclusionAI": "inclusionAI", "internlm": "InternLM", "InternScience": "InternScience", "JetBrains": "JetBrains",
    "kakaocorp": "Kakao", "LGAI-EXAONE": "LG AI Research", "LiquidAI": "Liquid AI", "meituan-longcat": "Meituan",
    "meta-llama": "Meta", "meta-models": "Meta", "microsoft": "Microsoft", "MiniMaxAI": "MiniMax", "mistralai": "Mistral AI",
    "moonshotai": "MoonshotAI", "nvidia": "NVIDIA", "openai": "OpenAI", "openbmb": "OpenBMB", "ornith-ai": "Ornith AI",
    "PaddlePaddle": "Baidu", "poolside": "Poolside", "Qwen": "Alibaba", "reflection": "Reflection", "sarvamai": "Sarvam AI",
    "skt": "SK Telecom", "stepfun-ai": "StepFun", "tencent": "Tencent", "thinkingmachines": "Thinking Machines",
    "trillionlabs": "Trillion Labs", "upstage": "Upstage", "xai-org": "xAI", "XiaomiMiMo": "Xiaomi", "zai-org": "ZhipuAI",
    "Zyphra": "Zyphra",
}
# a maker's pages outside its organisation
SITES = {"thinkingmachines": "https://thinkingmachines.ai/"}

# (dataset, task) -> the site's benchmark. All of these tasks are in percent
TASKS = {
    ("MathArena/aime_2026", "MathArena/aime_2026"): "aime2026",
    ("MathArena/hmmt_feb_2026", "MathArena/hmmt_feb_2026"): "hmmtfeb2026",
    ("MMMU/MMMU_Pro", "mmmu_pro_standard_10_options"): "mmmu-pro",
    ("MMMU/MMMU_Pro", "mmmu_pro_vision"): "mmmu-pro",
    ("SWE-bench/SWE-bench_Multilingual", "swe_bench_multilingual_%_resolved"): "swe-bench-multilingual",
}
# notes that tell of another measurement than the benchmark's own
OTHER = re.compile(r"(?i)\bwith (\w+ )?tools?\b|\bw/ ?tools?\b|\btool-(augmented|assisted)|text[- ]only|subset|agentic|\bhard\b"
                   r"|\bv2(?!\.\d)\b|pre-training|best[- ]of|majority|ensemble|\b(refined|modified|translated) version"
                   r"|pass@(?!1\b)\d|pass\^|pass³")


def pause(answer: Response) -> None:
    """Wait for Hugging Face's next window if few requests are left in this one: 'ratelimit: "api";r=4;t=133'."""
    m = re.search(r"\br=(\d+);t=(\d+)", answer.headers.get("ratelimit", ""))
    if m and int(m[1]) < MIN_LEFT:
        time.sleep(min(int(m[2]) + 1, WINDOW))


def models(client: Client) -> list[dict]:
    """All the models of MAKERS that have evaluation results. Without one of the makers there is no telling
    a withdrawn score from one that was not read, so an organisation that fails fails the source."""
    out, asked, patient = [], 0, True
    for org in MAKERS:
        url: Optional[str] = API.format(org)
        while url:
            asked += 1
            require(asked <= MAX_REQUESTS, f"more than {MAX_REQUESTS} requests")
            try:
                answer = client.get(url, max_bytes=20_000_000)
            except SourceError as e:
                if e.status != 429 or not patient:
                    raise
                patient = False         # once: the window is 5 minutes, longer than the client waits
                time.sleep(WINDOW)
                continue
            try:
                page = answer.json()
            except ValueError as e:
                raise SourceError(f"{url}: {e}") from e
            require(isinstance(page, list) and all(isinstance(m, dict) and str(m.get("id", "")).startswith(f"{org}/") for m in page),
                    f"{url}: not a list of {org}'s models")
            out += page
            following = re.search(r'<([^>]+)>;\s*rel="next"', answer.headers.get("link", ""))
            url = following[1] if following else None
            require(url is None or url.startswith(f"{HUB}/api/models?"), f"the next page is {url}")
            pause(answer)
    return out


def own(org: str, url: str) -> bool:
    """Is this page the maker's? No page named is its repository itself."""
    at = urlsplit(url)
    if at.hostname in ("huggingface.co", "hf.co"):
        return at.path.lower().startswith(f"/{org.lower()}/")
    return not url or org in SITES and url.startswith(SITES[org])


def fetch(client: Client, context: Context) -> list[Row]:
    rows = []
    for m in models(client):
        org = m["id"].split("/")[0]
        # every model of a maker, under any licence: that it exists, and its name
        context.models.append(Known(m["id"], publisher=MAKERS[org]))
        licences = {t for t in m.get("tags") or () if t.startswith("license:")}
        for record in m.get("evalResults") or ():
            data = record.get("data") or {}         # a record that Hugging Face could not read has an 'error' instead
            task = data.get("dataset") or {}
            benchmark = TASKS.get((task.get("id"), task.get("task_id")))
            if benchmark is None or "pullRequest" in record:
                continue
            if not (licences and licences <= LICENCES):
                context.drop("the repository has no open licence")
            elif row := read(m["id"], org, benchmark, record, context):
                rows.append(row)
    return hold_ambiguous(rows)


def read(model: str, org: str, benchmark: str, record: dict, context: Context) -> Optional[Row]:
    """The row of one record, or None, with the reason noted."""
    data = record["data"]
    source, notes = data.get("source") or {}, " ".join(str(data.get("notes") or "").split())
    day, url = str(data.get("date") or "")[:10], str(source.get("url") or "")
    if AA_MARK.search(f"{url} {source.get('name') or ''} {notes}"):
        return context.drop("from Artificial Analysis")
    if not own(org, url):
        return context.drop("cites someone else's page: not the maker's own score")
    if OTHER.search(notes):
        return context.drop("another measurement, by its notes")
    value = data.get("value")
    # one point or less may as well be a fraction
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 1 < value <= 100:
        return context.review(f"{model} on {benchmark}", f"{value!r} is not clearly a percentage")
    return Row(
        model=model, benchmark=benchmark, score=value / 100,
        source_url=f"{HUB}/{model}/blob/main/{quote(str(record.get('filename') or '.eval_results'))}",
        rank=0 if notes else 1, setting=notes[:120], run_date=day, publisher=MAKERS[org],
    )


def hold_ambiguous(rows: list[Row]) -> list[Row]:
    """Of a model's records for one benchmark the one without notes is its score: the others tell of a special
    setting. Hold those that differ and have nothing to choose by: taking the best would flatter the model."""
    top: dict[tuple[str, str], list[Row]] = {}
    for r in rows:
        k = (r.model, r.benchmark)
        if k not in top or r.rank > top[k][0].rank:
            top[k] = [r]
        elif r.rank == top[k][0].rank:
            top[k].append(r)
    unsure = {k for k, rs in top.items() if max(r.score for r in rs) - min(r.score for r in rs) > 0.01}
    return [replace(r, held="two different results, and nothing says which is the model's") if (r.model, r.benchmark) in unsure
            else r for r in rows]
