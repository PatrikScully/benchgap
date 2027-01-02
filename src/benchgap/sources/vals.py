"""Vals AI's own runs (https://www.vals.ai/benchmarks), read from the page of each benchmark.

Every page states CC BY 4.0 in its structured data. That is checked on every page at every
fetch, and a page without it is not used; robots.txt is read first and followed.

Its boards here are its own, never added to a benchmark of the same name from elsewhere:
on those its scores differ. Only the ones it has closed (ARCHIVED) are boards the site has
already. They get its scores once, as archived ones.

Each model has one row per benchmark, at the effort Vals chose. Of a table like
  {"zai/glm-5.4": {"accuracy": 61.2, "reasoning_effort": "max", "harness": "OpenHands"}}
the accuracy is a percentage.
"""
from __future__ import annotations

import html
import json
import re
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime

from .boards import capability, found
from .http import USER_AGENT, Client
from .identity import EFFORT_RANK
from .rows import Board, Context, Row, SourceError, reason, require

ID = "vals"
SITE = "https://www.vals.ai"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
MIN_ROWS = 1000


def _board(slug: str, label: str, area: str, description: str) -> Board:
    return Board(f"{label} (Vals AI)", area, f"{SITE}/benchmarks/{slug}", description, "vals-ai")


# its page -> (the version that was looked at, the board). Another version is another board
ACTIVE = {slug: (version, _board(slug, label, *about)) for slug, version, label, *about in (
    ("tax_agent_bench", "1", "Tax Agent Bench", "agentic-tool",
     "Agents answer 193 research questions on US tax, mostly corporate. Share answered fully correctly, lowered where"
     " the cited sources do not hold."),
    ("vibe-code-v1-1-1", "1.1.1", "Vibe Code Bench 1.1.1", "coding",
     "Building complete web applications from a description. Mean share of each application's tests that pass."),
    ("emb-v1-1", "1.1", "Excel Modeling Benchmark 1.1", "agentic-tool",
     "Agents build financial models in Excel from source files, some in a template and some from scratch."),
    ("fabv2-1", "2.1", "Finance Agent 2.1", "agentic-tool",
     "Agents do research tasks of entry-level financial analysts on company filings, graded by expert rubrics."),
    ("hlab", "1.1", "Harvey Legal Agent Benchmark 1.1", "agentic-tool",
     "Agents do legal work with documents, spreadsheets and presentations. A task passes only if it meets all its"
     " criteria."),
    ("legal_research", "2", "Legal Research Bench 2", "agentic-tool",
     "Agents research questions of US law with search tools. Share of answers that pass every check of their rubric."),
    ("terminal-bench-4-1", "4.1", "Terminal-Bench 4.1", "agentic-terminal",
     "Vals AI's own run of the 66 tasks of Terminal-Bench 4.1 with the Mini-SWE-agent harness."),
    ("mysterymechanism", "1", "MysteryMechanism", "agentic-tool",
     "Agents find hidden mathematical mechanisms by experiments of a limited number. Share recovered."),
    ("terminal-bench-science", "0.1", "Terminal-Bench-Science", "agentic-terminal",
     "Vals AI's own run of 70 research tasks that scientists contributed, with the Mini-SWE-agent harness."),
    ("biomysterybench", "1", "BioMysteryBench", "agentic-tool",
     "Agents solve bioinformatics problems from raw data. Mean of three runs; the benchmark is Anthropic's."),
    ("ioi", "2", "IOI 2024-2026", "coding",
     "The problems of three International Olympiads in Informatics. Mean share of the points."),
    ("code-migration-v1-1", "1.1", "Code Migration 1.1", "coding",
     "Rewriting working programs in another language. Share of hidden tests that pass."),
    ("programbench", "1", "ProgramBench, fully resolved", "coding",
     "Rebuilding 200 command-line programs from the executable and a specification. Only programs that pass all"
     " hidden tests count."),
    ("cyber", "1.1", "CyberBench 1.1", "agentic-tool",
     "Agents trigger known vulnerabilities of open-source programs and patch them. Mean of the two scores."),
    ("swebench-multimodal", "1", "SWE-bench Multimodal", "coding",
     "Vals AI's own run of 480 issues of JavaScript projects that are reported with screenshots."),
    ("medscribe", "1", "MedScribe", "general",
     "Writing clinical notes from conversations of doctors and patients, graded by expert rubrics."),
    ("public-benefits-bench", "1.1", "Public Benefits Bench 1.1", "general",
     "Questions on US food assistance (SNAP). Share of the experts' criteria that the answers meet."),
    ("srebench", "1", "SRE Bench", "agentic-tool",
     "Agents reverse engineer programs without their source code. Share of 262 instances solved."),
    ("immigration", "1", "Immigration Bench", "agentic-tool",
     "262 questions on US immigration law by experts. Mean share of each question's rubric items that are met."),
    ("medcode", "1", "MedCode", "general", "Giving hospital stays their diagnosis codes for billing (ICD-10-CM)."),
    ("a2j", "1", "Access to Justice", "general",
     "Guiding people without a lawyer through a legal problem, in 252 conversations. Share of the experts' criteria met."),
    ("sage", "1.1", "SAGE 1.1", "general",
     "Grading students' work in mathematics and computer science by the teacher's rubric. Accuracy balanced between"
     " points that apply and points that do not."),
    ("vcb-1-100-v1-1", "1.1", "Vibe Code Bench 1-100 1.1", "coding",
     "Extending a working web application over a long series of requests. Mean share of the requests done before the"
     " first failure."),
    ("autoform_hard", "0.2", "Autoform-Hard", "math",
     "Agents prove 56 theorems of graduate and research mathematics in Lean 4. Share accepted by the proof checker."),
    ("legal_bench", "1", "LegalBench", "knowledge", "Open-source tasks of legal reasoning, answered without tools."),
    ("skillsbench", "1", "SkillsBench, with skills", "agentic-tool",
     "Vals AI's own run of SkillsBench: agents do software tasks with task-specific instructions at hand."),
    ("cua_work", "1", "CUA-bench Work", "agentic-tool",
     "Agents do 40 tasks in professional desktop applications through screen, keyboard and mouse."),
    ("claimbench", "1", "ClaimBench", "general",
     "1,960 claims, each with an excerpt of a company report: does it support the claim, contradict it or say nothing?"),
    ("financial-coaching-bench", "1", "Financial Coaching Bench", "general",
     "Coaching a simulated household through a financial problem, in 256 conversations graded by rubrics."),
)}


def base(slug: str) -> str:
    return "vals-" + slug.replace("_", "-")


BOARDS = {base(slug): board for slug, (_, board) in ACTIVE.items()}

# its closed boards that the site has: page -> benchmark
ARCHIVED = {
    "vibe-code-v1-1": "vibecodebench",
    "fabv2": "financeagentv2",
    "gpqa": "vals-gpqa-diamond",
    "lcb": "vals-livecodebench",
    "mmlu_pro": "vals-mmlu-pro",
    "swebench": "vals-swe-bench",
    "terminal-bench-2-1": "vals-terminal-bench21",
}
# Vals AI ran these itself, so its own table replaces the copies that were frozen on 31 December 2026: a few
# of them were an older checkpoint's or a different run's (DeepSeek V4 Pro on Vibe Code Bench, 32 pp off)
CONTINUES = set(ARCHIVED.values())
# on these the site has Haiku 4.5's thinking run under the plain model: a second copy would count it twice
HAIKU_THINKING = "anthropic/claude-haiku-4-5-20251001-thinking"
HAIKU_THERE = {b for b in ARCHIVED.values() if b.startswith("vals-")}

LEFT_OUT = {
    "vals_index", "finance_index", "legal_index", "science_index",              # made of its other boards
    "vals_router_index", "web_search", "inference_provider", "harness-benchmark", "swarm_speed",    # not of models
    "cua_bench", "robo_bench",                                                  # a harness of its own for each model
    "rctbench", "time_horizon_index", "poker_agent", "rsi_index",               # points, ratings, no scores
    "multilingual-healthcare-tts", "voice-code-bench",                          # speech models
    "mental-health", "cyber_offense",                                           # no table
}
PERCENT = {"Accuracy", "Score", "All-Pass", "Task Pass Rate"}      # its names for a share of 100
KINDS = {"index": "a composite", "beta": "still a beta", "voice": "not of language models"}    # its groups to look at first

CLOSED = re.compile(r"archived benchmark|we no longer run", re.I)
# a model in another tool or mode than the board's: '-range' is a version for vetted security testers
VARIANT = re.compile(r"::|-(exa|perplexity|parallel|keenable|claude-code|factory|range)(-|$)|-(minimal|low|medium|high|xhigh)$")
# who makes the model, from the first part of its key; those not here are their own name
MAKERS = {"grok": "xai", "zai": "zhipuai", "kimi": "moonshotai", "mistralai": "mistral",
          "fireworks": "", "together": "", "baseten": "", "decision": ""}       # hosts, and a group of its own


class Site:
    """Its pages, as far as robots.txt allows."""

    def __init__(self, client: Client):
        self.client = client
        self.rules = robots(client.get(f"{SITE}/robots.txt", max_bytes=500_000).text())

    def get(self, path: str) -> str:
        require(path.startswith("/") and allowed(self.rules, path), f"{path}: not allowed by robots.txt")
        return self.client.get(SITE + path, max_bytes=20_000_000).text()


def robots(text: str) -> list[tuple[str, bool]]:
    """The (path, allowed) rules for everyone and for this client."""
    rules, agents, open_ = [], [], False
    for line in text.splitlines():
        field, _, value = (x.strip() for x in line.partition("#")[0].partition(":"))
        if field.lower() == "user-agent":
            agents = [*(agents if open_ else []), value.lower()]
            open_ = True
        elif field.lower() in ("allow", "disallow"):
            open_ = False
            if value and ("*" in agents or USER_AGENT.partition("/")[0] in agents):
                rules.append((value, field.lower() == "allow"))
    return rules


def allowed(rules: list[tuple[str, bool]], path: str) -> bool:
    """The longest rule that fits counts, and of two as long the one that allows (RFC 9309)."""
    fits = lambda rule: re.match(re.escape(rule).replace(r"\*", ".*").replace(r"\$", "$"), path)  # noqa: E731
    return max(((len(rule), ok) for rule, ok in rules if fits(rule)), default=(0, True))[1]


def dataset(page: str, url: str) -> dict:
    """The page's description of its data, which has to say that it is CC BY 4.0."""
    about = next((x for x in linked_data(page) if x.get("@type") == "Dataset"), {})
    require(about.get("license") == LICENSE and about.get("isAccessibleForFree") is True,
            f"{url} does not state CC BY 4.0 any more, but {about.get('license') or 'nothing'}")
    return about


def linked_data(page: str) -> list[dict]:
    out: list[dict] = []
    for text in re.findall(r'<script type="application/ld\+json">(.*?)(?:</script>|\Z)', page, re.S):
        data = json.loads(text)
        out += data if isinstance(data, list) else [data]
    return out


@dataclass
class Page:
    """A benchmark's page, checked."""
    metadata: dict
    scores: dict[str, dict]     # by model, as Vals names it
    harness: str                # '' if it does not say
    closed: bool


def read(site: Site, slug: str) -> Page:
    path = f"/benchmarks/{slug}"
    page = site.get(path)
    measured = dataset(page, path).get("variableMeasured") or [""]
    # the table with the efforts is a file of its own, whose name changes with every edit
    view = re.search(r"&quot;benchmarkViewUrl&quot;:\[0,&quot;(/[^&\"]+)&quot;\]", page)
    require(view, f"{path}: no table")
    data = json.loads(site.get(view[1]))
    about, scores = data["metadata"], data["tasks"]["overall"]
    require(about["slug"] == slug, f"{path}: the table is of {about['slug']}")
    require(measured[0] in PERCENT and about.get("accuracy_label") in (None, "Accuracy"),
            f"{path}: measures {about.get('accuracy_label') or measured[0]!r}")
    scores = {model: r for model, r in scores.items() if r.get("accuracy") is not None}
    require(scores, f"{path}: no scores")
    for model, r in scores.items():
        require(0 <= r["accuracy"] <= 100, f"{path}: {model} has {r['accuracy']}")
    harness, n = Counter(r.get("harness") or "" for r in scores.values()).most_common(1)[0]
    require(n >= 0.8 * len(scores), f"{path}: a mix of harnesses")
    # a tag that is never closed ends with the page: looking for the end of each again and again takes minutes
    text = html.unescape(re.sub(r"<[^>]+(>|\Z)", " ", re.sub(r"<(script|style)\b.*?(</\1>|\Z)", " ", page, flags=re.S)))
    return Page(about, scores, harness, bool(about.get("archived") or CLOSED.search(" ".join(text.split()))))


def table(page: Page, slug: str, benchmark: str, context: Context) -> list[Row]:
    rows = []
    for model, r in page.scores.items():
        effort = str(r.get("reasoning_effort") or r.get("compute_effort") or "")
        if VARIANT.search(model) or (r.get("harness") or "") != page.harness:
            context.drop("another harness, tool or mode than the board's")
            continue
        if model == HAIKU_THINKING and benchmark in HAIKU_THERE:
            context.drop("a run the site has already, under the plain model")
            continue
        maker = model.partition("/")[0]
        rows.append(Row(
            model=model, benchmark=benchmark, score=r["accuracy"] / 100, source_url=f"{SITE}/benchmarks/{slug}",
            rank=rank(effort), setting=", ".join(filter(None, (effort, page.harness or page.metadata.get("harness")))),
            publisher=MAKERS.get(maker, maker), held="only run at low effort so far" if effort in ("minimal", "low") else "",
        ))
    return rows


def rank(effort: str) -> float:
    """Some makers give the effort as a number up to 1."""
    return 6 * float(effort) if re.fullmatch(r"[01](\.\d+)?", effort) else EFFORT_RANK.get(effort, EFFORT_RANK[""])


def listed(site: Site) -> dict[str, str]:
    """The benchmarks on its index, by page: the closed ones are not in this list."""
    items = next((x["itemListElement"] for x in linked_data(site.get("/benchmarks")) if x.get("@type") == "ItemList"), [])
    out = {x["url"].removeprefix(f"{SITE}/benchmarks/"): x["name"] for x in items}
    require(len(out) > len(ACTIVE) / 2, f"{len(out)} benchmarks on its index")
    return out


def fetch(client: Client, context: Context) -> list[Row]:
    site = Site(client)
    index = listed(site)
    have = {r.benchmark for r in context.last_good}
    rows: list[Row] = []
    done: set[str] = set()
    gone: dict[str, str] = {}       # boards that are not on the index any more
    updated, family = [""], {}

    for slug in [*ACTIVE, *sorted(index.keys() - ACTIVE.keys() - ARCHIVED.keys() - LEFT_OUT)]:
        # a board's name here, and those of its other versions
        known = sorted(b for b in have if re.fullmatch(re.escape(base(slug)) + r"(-v[\d-]+)?", b)) or [base(slug)]
        try:
            require(re.fullmatch(r"[\w.-]+", slug), f"{slug!r}: not a page's name")
            page = read(site, slug)
            group = page.metadata.get("industry")
            require(slug in ACTIVE or group not in KINDS, f"{KINDS.get(group)}")
            benchmark = version(page, slug, family, context)
            rows += table(page, slug, benchmark, context)
        except (SourceError, LookupError, ValueError, TypeError, AttributeError) as e:
            why = reason(e)
            done.update(known)
            for b in known:
                if slug not in index and getattr(e, "status", None) == 404:
                    gone[b] = "no longer on Vals AI's site"
                elif slug in ACTIVE or b in have:
                    context.fail(b, why)
                else:
                    context.review(f"Vals AI's {index[slug]} ({slug})", why)
            continue
        done.add(benchmark)
        updated.append(page.metadata["updated"])
        if page.closed:
            context.close(benchmark, "Vals AI no longer runs it")
        elif slug not in index:
            gone[benchmark] = "no longer on Vals AI's index"
    for b in sorted(have - done - context.closed.keys() - set(ARCHIVED.values())):
        gone.setdefault(b, "replaced by a newer version, or no longer on Vals AI's index")
    context.gone(gone)

    for slug, benchmark in ARCHIVED.items():
        if benchmark in have:       # once is enough: run.py keeps the rows of a closed board
            continue
        try:
            rows += table(read(site, slug), slug, benchmark, context)
            context.close(benchmark, "Vals AI no longer runs it")
        except (SourceError, LookupError, ValueError, TypeError, AttributeError) as e:
            context.fail(benchmark, e)
    context.upstream = max(updated)
    return released(site, without_decision_modes(rows, context), context)


def version(page: Page, slug: str, family: dict[str, str], context: Context) -> str:
    """The benchmark a page is about today: one the adapter names, or one found now."""
    about, now = page.metadata, str(page.metadata["version"])
    pinned, board = ACTIVE.get(slug, (None, None))
    if now == pinned:
        family[about.get("family")] = board.capability
        return base(slug)
    ending = "-" + now.replace(".", "-")
    name = base(slug) if board is None and base(slug).endswith(ending) else f"{base(slug)}-v{ending[1:]}"
    title = about["benchmark"] if now in about["benchmark"] else f"{about['benchmark']} {now}"
    new = found(f"{title} (Vals AI)", f"{SITE}/benchmarks/{slug}", "vals-ai", "Vals AI")
    context.boards[name] = replace(new, capability=board.capability if board else
                                   family.get(about.get("family"), capability(about["benchmark"])))
    if board:
        context.close(base(slug), f"Vals AI replaced version {pinned} by {now}")
    return name


def without_decision_modes(rows: list[Row], context: Context) -> list[Row]:
    """Drop 'decision/gpt-6-luna': the model of that name, asked for probabilities instead of answers."""
    models = {r.model.rpartition("/")[2] for r in rows if not r.model.startswith("decision/")}
    out = [r for r in rows if not (r.model.startswith("decision/") and r.model.rpartition("/")[2] in models)]
    context.drop("a decision mode, not the model itself", len(rows) - len(out))
    return out


def released(site: Site, rows: list[Row], context: Context) -> list[Row]:
    """Add the models' release dates, from their own pages; each is looked up once."""
    dates = {r.model: r.release for r in context.last_good if r.release}
    old = set(ARCHIVED.values())
    for model in sorted({r.model for r in rows if r.benchmark not in old} - dates.keys()):
        dates[model] = release(site, model)
    return [replace(r, release=dates.get(r.model, "")) for r in rows]


def release(site: Site, model: str) -> str:
    """'' if there is no page or no date: then the day the model was first seen counts."""
    path = f"/models/{model.replace('/', '_')}"
    try:
        page = site.get(path)
        dataset(page, path)
        return datetime.strptime(re.search(r"Release Date:\s*(\w+ \d+, \d{4})", page)[1], "%b %d, %Y").date().isoformat()
    except (SourceError, ValueError, TypeError):
        return ""
