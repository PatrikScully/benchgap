"""The scores that model makers report for their own models, as collected by models.dev
(https://github.com/sst/models.dev, MIT): one TOML file per model, edited by many people.

Only a maker's own page counts (MAKERS: each lab's sites and organisations). Everything
else its entries cite is left out: Artificial Analysis and the aggregators, also where a
maker repeats their numbers; other labs' runs of a rival's model; and the boards, which
are measured differently than the makers do, or are read from their owners by another adapter.

A benchmark is mapped to the site's by its name and version (BENCHMARKS), and by what its
other fields say of tools, subset and metric (benchmark()); what is not in the tables is not
used. On 2027-01-01, 513 of the 533 scores the site had already were the same.
"""
from __future__ import annotations

import io
import re
import tarfile
from collections import defaultdict
from dataclasses import replace
from typing import Optional
from urllib.parse import urlsplit

from .http import Client
from .identity import key
from .rows import AA_MARK, BLOCKED_HOSTS, Board, Context, Known, Row, SourceError, real_date, require

ID = "models-dev"
URL = "https://codeload.github.com/sst/models.dev/tar.gz/refs/heads/dev"
MIN_ROWS = 600
MIN_FILES, MIN_ENTRIES = 1000, 1500     # 1,212 and 1,817 on 2027-01-01
CONTINUES: set[str] = set()
BOARDS: dict[str, Board] = {}

# lab, as models.dev names it -> where it publishes: hosts, or organisations on a shared host
MAKERS = {
    "abacusai": {"abacus.ai"},
    "affine": {"huggingface.co/affine-sn120"},
    "alibaba": {"huggingface.co/qwen", "qwen.ai", "alibabacloud.com"},
    "amazon": set(),
    "anthropic": {"anthropic.com"},
    "cohere": {"huggingface.co/coherelabs"},
    "deepreinforce": {"huggingface.co/deepreinforce-ai"},
    "deepseek": {"huggingface.co/deepseek-ai", "api-docs.deepseek.com"},
    "fireworks": {"fireworks.ai"},
    "google": {"deepmind.google", "blog.google"},
    "huawei": {"huggingface.co/openpangu"},
    "inclusionai": {"huggingface.co/inclusionai"},
    "kwaipilot": {"huggingface.co/kwaipilot"},
    "meituan": {"huggingface.co/meituan-longcat", "github.com/meituan-longcat"},
    "meta": {"huggingface.co/meta-models", "research.meta.ai", "ai.meta.com", "dev.meta.ai"},
    "microsoft": {"microsoft.ai"},
    "minimax": {"huggingface.co/minimaxai", "minimax.io"},
    "mistral": {"huggingface.co/mistralai", "mistral.ai"},
    "moonshotai": {"huggingface.co/moonshotai", "kimi.com"},
    "nvidia": {"huggingface.co/nvidia", "research.nvidia.com"},
    "openai": {"openai.com", "deploymentsafety.openai.com"},
    "poolside": {"poolside.ai"},
    "prime-intellect": {"huggingface.co/primeintellect"},
    "reflection": {"huggingface.co/reflection"},
    "sakana": {"sakana.ai", "console.sakana.ai"},
    "stepfun": {"stepfun.com", "static.stepfun.com"},
    "subquadratic": {"subq.ai"},
    "tencent": {"huggingface.co/tencent"},
    "thinkingmachines": {"thinkingmachines.ai"},
    "xai": {"x.ai"},
    "xiaomi": {"huggingface.co/xiaomimimo", "mimo.xiaomi.com"},
    "zhipuai": {"huggingface.co/zai-org", "z.ai"},
}
AGGREGATORS = {*BLOCKED_HOSTS, "openrouter.ai", "kaggle.com"}
OTHER_BOARDS = {"epoch.ai", "labs.scale.com", "tbench.ai", "aider.chat", "lastexam.ai", "deepswe.datacurve.ai",
                "mercor.com", "swebench.com", "arxiv.org"}

# benchmark (plain()) -> version, '' if none is given -> the site's benchmark
BENCHMARKS = {
    "agentslastexam": {"": "agentslastexam", "1": "agentslastexam"},
    "aime": {"2026": "aime2026"},
    "aime2026": {"": "aime2026"},
    "aime26": {"": "aime2026"},
    "arcagi1": {"": "arcagi1"},
    "arcagi2": {"": "arc-agi-2"},
    "automationbench": {"": "automationbench", "1.0.6": "automationbench", "1.5": "automation-bench-zapier15"},
    "babyvision": {"": "babyvision"},
    "browsecomp": {"": "browsecomp"},
    "chartography": {"": "chartography"},
    "charxivreasoning": {"": "charxiv"},
    "claweval": {"": "claw-eval", "1.1": "claw-eval"},
    "cursorbench": {"3.2.0": "cursor-bench32", "4.0": "cursor-bench40"},
    "cybergym": {"": "cybergym"},
    "deepsearchqa": {"": "deepsearchqa"},
    "deepswe": {"": "deepswe", "1.1": "deepswe"},
    "erqa": {"": "erqa"},
    "exploitbench": {"": "exploitbench"},
    "exploitgym": {"": "exploitgym"},
    "financeagent": {"2": "financeagentv2"},
    "frontiercode": {"1.1": "frontiercode", "1.1 main": "frontiercode", "2.0": "frontiercode-2"},
    "frontierswe": {"2": "frontierswev2"},
    "gpqadiamond": {"": "gpqa-diamond"},
    "healthbenchprofessional": {"": "healthbenchprofessional"},
    "hleverified": {"": "hleverified"},
    "humanityslastexam": {"": "hle"},
    "ifbench": {"": "ifbench"},
    "imoanswerbench": {"": "imoanswerbench"},
    "jobbench": {"": "jobbench"},
    "labbench": {"2": "labbench2"},
    "livecodebench": {"6": "livecodebench-v6"},
    "livecodebenchpro": {"": "livecodebench-pro"},
    "longbench": {"2": "longbench-v2"},
    "lvbench": {"": "lvbench"},
    "matharenaapex": {"": "apex"},
    "mathvision": {"": "mathvision"},
    "mcpatlas": {"": "mcpatlas"},
    "mmlupro": {"": "mmlu-pro"},
    "mmmupro": {"": "mmmu-pro"},
    "mrcrv2": {"": "mrcrv2"},
    "nl2repo": {"": "nl2repo"},
    "omnidocbench": {"1.5": "omnidocbench15"},
    "osworld": {"2.1": "osworld-2-1"},
    "osworldverified": {"": "osworld-verified"},
    "programbench": {"": "programbench"},
    "realworldqa": {"": "realworldqa"},
    "scicode": {"": "scicode"},
    "screenspotpro": {"": "screenspot-pro"},
    "secbenchpro": {"": "secbenchpro"},
    "simplevqa": {"": "simplevqa"},
    "skillsbench": {"1.1": "skills-bench"},
    "sweatlascodebaseqna": {"": "swe-atlas-codebase-qna"},
    "sweatlasqna": {"": "swe-atlas-codebase-qna"},
    "swebenchmultilingual": {"": "swe-bench-multilingual"},
    "swebenchmultimodal": {"": "swe-bench-multimodal"},
    "swebenchpro": {"": "swe-bench-pro", "1": "swe-bench-pro"},
    "swebenchverified": {"": "swe-bench-verified"},
    "swemarathon": {"": "swemarathon", "1.1": "swemarathon"},
    # 3.0 and 4.1 are the board owner's runs on the site, not the makers'
    "terminalbench": {"2.0": "terminal-bench#terminal-bench-2-0", "2.1": "terminal-bench#terminal-bench-2-1",
                      "4.0": "terminal-bench"},
    "terminalbenchscience": {"": "terminal-bench-science", "0.1": "terminal-bench-science"},
    "tooldecathlon": {"": "toolathlon"},
    "toolathlon": {"": "toolathlon"},
    "toolathlonverified": {"": "toolathlonverified"},
    "zerobench": {"": "zerobench"},
}
# benchmarks that the site has as one for each subset
SUBSETS = {
    "biomysterybench": {"human-difficult": "biomysterybenchhumandifficult", "human-solvable": "biomysterybenchhumansolvable"},
    "frontiermath 2": {"tier 1-3": "frontiermathv2tiers13", "tier 4": "frontiermathv2tier4"},
    "frontiercode 1.1": {"extended": "frontiercode11extended"},
    "hmmt": {"february 2026": "hmmtfeb2026", "november 2025": "hmmtnov2025"},
}
WITH_TOOLS = {"babyvision": "babyvision-python", "chartography": "chartography-with-tools", "hle": "hlewithtools",
              "mathvision": "mathvision-python", "mmmu-pro": "mmmu-pro-python", "zerobench": "zerobench-python"}
NO_TOOLS = {"charxiv": "charxiv-no-tools", "hle": "hlenotools"}
# known, and not used: the site has more than one version or metric of them, or none that is the same
LEFT_OUT = {"gdppdf", "healthbench", "hlediamond", "livecodebench", "osworld 2.0", "terminalbench 3.0", "terminalbench 4.1"}

# the whole benchmark, or its usual public part, in the makers' words
DATASETS = {"", "public", "full set", "full set, text + mm", "main", "corrected annotations", "private set",
            "600 public tasks", "600-task public subset", "vals ai private test set", "87 tasks", "public subset",
            "1811 verified and revised items", "qwen refined and corrected task set", "11 subtasks"}
METRICS = {
    "", "%", "accuracy", "average coverage", "avg@10", "avg@16", "avg@3", "avg@4", "em", "f1",
    "length-normalized weighted rubric score", "macro-average", "mean partial score", "mean reward", "mean rubric score",
    "mean single-attempt pass rate", "mean@5", "offline subset", "partial score", "pass rate", "pass@1", "pass@5", "pass^3",
    "percent", "percent resolved", "resolve rate", "resolved", "score", "share of rollouts passing at least 95% of tests",
    "strict pass rate", "strict-pass", "success rate",
}
NOT_A_SHARE = re.compile(r"\belo\b|rating|index|usd|brier|edit distance|tasks solved|log-skill|almost|dominance|win rate"
                         r"|wins or ties|^mmr$|pass@12", re.I)

TOOLS = re.compile(r"\bwith (tools|python|code)|\bw/ ?(tools|python)|python tool", re.I)
PLAIN = re.compile(r"\b(no|without) (tools|python|code interpreter)|\bw/o ?tools", re.I)
SPECIAL = re.compile(r"agentic|release evaluation|machine learning subset|union over", re.I)

# their new versions have other scales: of a model released after these rules were made, a
# score that does not name its version has to be looked at
DRIFT = {"agentslastexam", "automationbench", "deepswe", "swebenchpro", "swemarathon", "terminalbenchscience"}
RULES_MADE = "2026-12-31"
# of these the scores without a version are of models older than the version in the site's column (GLM-5.2 on
# SWE-Marathon; 1.1 is GLM-5.3's): a new score has to name its version, whenever the model was released
RESCALED = {"automationbench", "swemarathon"}
# of these the site's column has two metrics already (a share of tests or of tasks, a partial score or pass@1),
# which entries call 'score' or nothing: no score is added to it
MIXED = {"agentslastexam", "programbench"}
# no score in common with the site yet that shows it is the same measurement
UNPROVEN = {"automation-bench-zapier15", "frontiercode-2", "zerobench"}
# the makers' column -> Artificial Analysis's own run of the same benchmark
AA_COLUMN = {
    "terminal-bench": "aa-terminal-bench4", "terminal-bench#terminal-bench-2-1": "aa-terminal-bench21",
    "automationbench": "aa-automation-bench", "gpqa-diamond": "aa-gpqa-diamond", "hle": "aa-hle", "hlenotools": "aa-hle",
    "scicode": "aa-sci-code", "ifbench": "aa-if-bench", "mmmu-pro": "aa-mmmu-pro", "mmlu-pro": "aa-mmlu-pro",
}
SAME = 0.0006           # equal to 0.1 pp, the digits that makers report
COPIED = 5              # this many scores, all equal to another model's, are the other model's
GIVE_UP = 3             # unreadable model cards, before the others wait for the next run
ASK_ABOUT = 5           # makers' models with a benchmark the tables do not have, before it is reported


def models(archive: bytes) -> tuple[str, dict[str, dict]]:
    """The commit and the model files of the repository's archive, by 'lab/model'. Nothing is extracted."""
    import tomllib      # Python 3.11, the package itself runs on 3.10

    out = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
            for member in tar:
                m = re.fullmatch(r"[^/]+/models/([^/]+/.+)\.toml", member.name)
                if m and member.isreg():        # there are links too
                    require(member.size < 1_000_000, f"{member.name} is too large")
                    out[m[1]] = tomllib.loads(tar.extractfile(member).read().decode("utf-8"))
            commit = tar.pax_headers.get("comment", "")
    except (tarfile.TarError, OSError, EOFError, ValueError) as e:
        raise SourceError(f"{URL}: {e}") from e
    require(re.fullmatch(r"[0-9a-f]{40}", commit), f"{URL}: no commit in the archive")
    return commit, out


def plain(name: str) -> str:
    name = name.lower().replace("τ", "tau").replace("²", "2").replace("³", "3")
    return re.sub(r"[^a-z0-9]", "", name)


def name_version(entry: dict) -> tuple[str, str]:
    """('terminalbench', '2.1') from the version field, or from the end of the name: 'Terminal-Bench 2.1'."""
    name, version = entry["name"], str(entry.get("version") or "").lower().strip().removeprefix("v")
    if not version and not re.match(r"arc-agi|aime|lab-bench", name, re.I):
        if m := re.search(r"[\s-]v?(\d+(\.\d+)*)$", name, re.I):
            name, version = name[:m.start()], m[1]
    return plain(name), version


def words(entry: dict, *fields: str) -> str:
    return " ; ".join(str(entry[f]) for f in fields if entry.get(f))


def benchmark(entry: dict) -> tuple[Optional[str], str]:
    """The site's benchmark an entry is a score of, or None and why not."""
    name, version = name_version(entry)
    dataset, metric = str(entry.get("dataset") or "").lower(), str(entry.get("metric") or "").lower()
    said = words(entry, "variant", "dataset", "harness").lower()
    if NOT_A_SHARE.search(metric) or (name == "programbench" and "almost" in said):
        return None, "not a share of the benchmark"
    subsets = SUBSETS.get(f"{name} {version}".strip()) or SUBSETS.get(name, {})
    subset = subsets.get(dataset or version)
    if subset:
        return subset, ""
    site = BENCHMARKS.get(name, {}).get(version)
    if site is None:
        return None, "another subset" if subsets else "no such benchmark here"

    if name == "osworld":
        if "partial" not in metric and metric != "offline subset":
            return None, "another metric"
        return ("osworld-2-1-offline" if "offline" in f"{metric} {said}" else site), ""
    if (name == "agentslastexam" and metric.startswith("pass")) or (name == "claweval" and "multimodal" in said) \
            or (name == "zerobench" and metric not in ("", "pass@5")) or (metric == "pass@5" and name != "zerobench"):
        return None, "another metric"
    if "offline" in said:
        return None, "run without network access"
    if site == "hle" and dataset.startswith("text"):
        return ("hlewithtools" if TOOLS.search(said) else "hlenotools"), ""
    if dataset not in DATASETS:
        return None, "another subset"
    if PLAIN.search(said):
        return NO_TOOLS.get(site, site), ""
    return (WITH_TOOLS.get(site, site) if TOOLS.search(said) else site), ""


def reporter(lab: str, url: str) -> str:
    """Whose page a score is from: '' for the model's own maker, else why it is not used."""
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.").lower()
    page = f"{host}/{parts.path.strip('/').split('/')[0].lower()}"
    if parts.scheme != "https":
        return "from a page without https"
    if {host, page} & MAKERS.get(lab, set()):
        return ""
    if host in AGGREGATORS:
        return "from an aggregator"
    if host in OTHER_BOARDS:
        return "from a board's own site"
    if any({host, page} & pages for pages in MAKERS.values()):
        return "reported by another lab"
    return f"scores from {page if host in ('huggingface.co', 'github.com') else host or url}"


def fetch(client: Client, context: Context) -> list[Row]:
    commit, files = models(client.get(URL, max_bytes=50_000_000).body)
    context.upstream = commit
    entries = [(model, about, e) for model, about in sorted(files.items()) for e in about.get("benchmarks", [])]
    require(len(files) >= MIN_FILES and len(entries) >= MIN_ENTRIES, f"{len(files)} models with {len(entries)} scores")

    rows = []
    unknown: dict[str, set[str]] = defaultdict(set)     # benchmark -> the makers' models on it
    for model, about, entry in entries:
        row = score(model, about, entry, context, unknown)
        if row:
            rows.append(row)
    for name, who in sorted(unknown.items()):
        if len(who) >= ASK_ABOUT:
            context.review(f"benchmark {name}", f"{len(who)} models have it, reported by their makers")
    context.models = [known(model, about) for model, about in sorted(files.items()) if not AA_MARK.search(model)]
    rows = no_vague_hle(rows, context)
    return hold_copies(not_cited(rows, client, context), context)


def known(model: str, about: dict) -> Known:
    release = real_date(str(about.get("release_date") or ""))       # some are a month only
    return Known(model, str(about.get("name") or ""), release, model.split("/")[0])


def score(model: str, about: dict, entry: dict, context: Context, unknown: dict[str, set[str]]) -> Optional[Row]:
    """One entry as a row, or None: counted, or put before a person if it is new."""
    value, source = entry.get("score"), entry.get("source")
    if not isinstance(entry.get("name"), str) or not isinstance(source, str) or type(value) not in (int, float):
        context.drop("no name, source or number")
        return None
    said = words(entry, "name", "variant", "dataset", "harness", "source")
    if AA_MARK.search(said):
        context.drop("Artificial Analysis's")
        return None
    who = reporter(model.split("/")[0], source)
    site, why = benchmark(entry)
    if who.startswith("scores from"):
        if site:
            context.review(f"{model.split('/')[0]}: {who}", "is this the maker's own page? (MAKERS in models_dev.py)")
        who = "from an unknown page"
    if not who and "decision index" in said.lower():
        who = "a multiple-choice run for the Decision Index"
    if who or site is None:
        context.drop(who or why)
        name = " ".join(name_version(entry)).strip()
        if not who and why == "no such benchmark here" and name not in LEFT_OUT:
            unknown[name].add(model)
        return None
    metric = str(entry.get("metric") or "").lower()
    if metric not in METRICS:
        context.review(f"metric {metric!r} of {site}", f"new ({model}): a share of the benchmark?")
        return None
    if not 0 <= value <= 100:       # always percentages: 0.9 is 0.9%
        context.review(f"{model} on {site}", f"{value} is not a percentage")
        return None

    k = known(model, about)
    name, version = name_version(entry)
    held = ""
    if (context.resolve(model), site) in context.baseline:
        pass        # the site has one: this one is only compared with it
    elif name in MIXED:
        held = f"which metric of {entry['name']}?"
    elif name in DRIFT and not version and (name in RESCALED or k.release > RULES_MADE):
        held = f"which version of {entry['name']}?"
    elif site in UNPROVEN:
        held = "not shown to be the site's benchmark of this name"
    return Row(
        model=model, benchmark=site, score=round(value / 100, 6), source_url=source, rank=rank(entry, site),
        setting=words(entry, "variant", "harness"), run_date=real_date(str(entry.get("date") or "")),
        name=k.name, release=k.release, publisher=k.publisher, held=held)


def rank(entry: dict, site: str) -> float:
    """Which of a model's scores on a benchmark: the full set before its text-only part, a plain run before
    a special one, and on Terminal-Bench 2.1 its own harness, as on the site. Then the highest (rows.order)."""
    said = words(entry, "dataset", "variant").lower()
    return (4 * ("text-only" not in said and not said.startswith("text"))
            + 2 * (not SPECIAL.search(str(entry.get("variant") or "")))
            + (site.endswith("2-1") and "terminus" in words(entry, "harness", "variant").lower()))


def no_vague_hle(rows: list[Row], context: Context) -> list[Row]:
    """Leave out a new HLE score that does not say if tools were used, for a model that has one that does."""
    slug = lambda r: context.resolve(r.model) or key(r.model)  # noqa: E731
    clear = {slug(r) for r in rows if r.benchmark in ("hlewithtools", "hlenotools")}
    clear |= {s for s, b in context.baseline if b in ("hlewithtools", "hlenotools")}
    out = [r for r in rows if r.benchmark != "hle" or slug(r) not in clear or (slug(r), "hle") in context.baseline]
    context.drop("HLE, with or without tools not stated", len(rows) - len(out))
    return out


def not_cited(rows: list[Row], client: Client, context: Context) -> list[Row]:
    """Look up the site's new scores on their model cards, and leave out those a card marks as Artificial Analysis's.

    models.dev does not always say so: two of Muse Glimmer 1.5's are '(AA)' on its card only. Cards are where that
    can be read; a score was looked up once if it is among the last good rows. One that is not in a card's text, but
    in a picture, stays.
    """
    done = {(r.model, r.benchmark, r.score) for r in context.last_good if not r.held}
    cards: dict[str, Optional[list[str]]] = {}
    out = []
    for r in rows:
        slug = context.resolve(r.model)
        if "//huggingface.co/" in r.source_url and (slug, r.benchmark) not in context.baseline \
                and (r.model, r.benchmark, r.score) not in done:
            repository = "/".join(r.source_url.split("/")[3:5]).split("?")[0].split("#")[0]
            if repository not in cards:
                failed = sum(c is None for c in cards.values())
                cards[repository] = card(client, repository) if failed < GIVE_UP else None
            if cards[repository] is None:
                r = replace(r, held=r.held or "its model card could not be read")
            elif cited(cards[repository], r.score):
                context.drop("Artificial Analysis's, by the model card")
                continue
        out.append(r)
    return out


def card(client: Client, repository: str) -> Optional[list[str]]:
    """A model card in pieces that each tell of one thing: the rows of its tables, and its sentences."""
    try:
        text = client.get(f"https://huggingface.co/{repository}/raw/main/README.md", max_bytes=5_000_000).text()
    except (SourceError, UnicodeDecodeError):
        return None
    lines = re.sub(r"<tr.*?</tr>", lambda m: m[0].replace("\n", " "), text, flags=re.S | re.I).splitlines()
    return [x for line in lines for x in ([line] if line.lstrip().startswith(("|", "<")) else re.split(r"(?<=[.!?]) ", line))]


def cited(lines: list[str], score: float) -> bool:
    """Is a score on a card only where Artificial Analysis is named?"""
    percent = round(score * 100, 4)
    number = re.compile(rf"(?<![\d.]){re.escape(f'{percent:g}')}{'(0+)?' if percent % 1 else '([.]0+)?'}(?![\d]|[.]\d)")
    found = [line for line in lines if number.search(line)]
    return bool(found) and all(AA_MARK.search(line) for line in found)


def hold_copies(rows: list[Row], context: Context) -> list[Row]:
    """Hold what may not be a model's own score: one equal to Artificial Analysis's, and all new ones of a
    model whose scores are those of another model of the same lab (a preview listed with the final model's)."""
    slug = {r.model: context.resolve(r.model) or key(r.model) for r in rows}
    scores: dict[str, dict[str, set[float]]] = defaultdict(lambda: defaultdict(set))
    for (s, b), v in context.baseline.items():
        scores[s][b].add(v)
    labs = defaultdict(set)
    for r in rows:
        scores[slug[r.model]][r.benchmark].add(r.score)
        labs[r.publisher].add(slug[r.model])
    new: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        if (slug[r.model], r.benchmark) not in context.baseline:
            new[r.model].append(r)

    same = lambda r, other: any(abs(r.score - v) < SAME for v in scores[other].get(r.benchmark, ()))  # noqa: E731
    copies = {}
    for model, own in new.items():
        if len({r.benchmark for r in own}) >= COPIED:
            twin = next((o for o in sorted(labs[own[0].publisher] - {slug[model]}) if all(same(r, o) for r in own)), None)
            if twin:
                copies[model] = f"all its new scores are those of {twin}"
    out = []
    for r in rows:
        held = r.held
        if r in new.get(r.model, ()):
            aa = context.baseline.get((slug[r.model], AA_COLUMN.get(r.benchmark, "")))
            if r.model in copies:
                held = copies[r.model]
            elif aa is not None and abs(r.score - aa) < SAME:
                held = "not clear that the maker measured it"      # (the rows are public: not whose score it equals)
        out.append(replace(r, held=held))
    return out
