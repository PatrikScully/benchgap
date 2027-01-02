"""Vals AI's adapter (benchgap.sources.vals): offline, on small made-up pages."""
import html
import json

import pytest

from benchgap.sources import baseline, checks, vals
from benchgap.sources.identity import Identity, check_table
from benchgap.sources.rows import Context, Row, SourceError, best
from test_sources import BASELINE, DAY, Answer, baseline_rows, client, http_error

ROBOTS = "User-agent: *\nAllow: /\nDisallow: /api/Mail\n"
TABLE = {"openai/gpt-6.3-astra": {"accuracy": 61.25, "reasoning_effort": "max"}, "zai/glm-5.4": {"accuracy": 40, "reasoning_effort": "high"}}


class Web:
    """Vals AI's site: every active and closed benchmark with a good page, unless a test changes it."""

    def __init__(self):
        self.robots, self.asked = ROBOTS, []
        self.index = {slug: f"Name of {slug}" for slug in vals.ACTIVE}
        self.boards = {slug: self.board(slug, v) for slug, (v, _) in vals.ACTIVE.items()}
        self.boards |= {slug: self.board(slug, "1", text="Archived Benchmark") for slug in vals.ARCHIVED}
        self.dates = {"openai/gpt-6.3-astra": "Dec 11, 2026"}

    @staticmethod
    def board(slug, version, scores=TABLE, license=vals.LICENSE, measured="Accuracy", text="A benchmark", **about):
        return {"license": license, "measured": measured, "text": text, "scores": scores, "metadata": {
            "slug": slug, "version": version, "benchmark": slug.upper(), "updated": "2026-12-31", "family": slug, "industry": "coding", **about}}

    @staticmethod
    def linked(**data):
        return f'<script type="application/ld+json">{json.dumps([data])}</script>'

    def page(self, path):
        if path == "/robots.txt":
            return self.robots
        if path == "/benchmarks":
            return self.linked(**{"@type": "ItemList", "itemListElement": [{"url": f"{vals.SITE}/benchmarks/{s}", "name": n} for s, n in self.index.items()]})
        kind, name = path.strip("/").split("/")
        if kind == "models":
            date = {m.replace("/", "_"): d for m, d in self.dates.items()}[name]
            return self.linked(**{"@type": "Dataset", "license": vals.LICENSE, "isAccessibleForFree": True}) + f"<p>Release Date: {date} </p>"
        if kind == "tables":
            b = self.boards[name]
            return json.dumps({"metadata": b["metadata"], "tasks": {"overall": b["scores"]}})
        b = self.boards[name]
        props = html.escape(json.dumps({"benchmarkViewUrl": [0, f"/tables/{name}"]}, separators=(",", ":")))
        return (self.linked(**{"@type": "Dataset", "license": b["license"], "isAccessibleForFree": True, "variableMeasured": [b["measured"], "Cost"]})
                + f'<astro-island props="{props}"></astro-island><script>"archived benchmark"</script><h1>{b["text"]}</h1>')

    def open(self, req, timeout):
        path = req.full_url.removeprefix(vals.SITE)
        self.asked.append(path)
        try:
            return Answer(self.page(path).encode(), {}, req.full_url)
        except KeyError:
            raise http_error(404) from None

    def fetch(self, **context):
        c, _, self.pauses = client()
        c._open = self.open
        context = Context(today=DAY, **context)
        return vals.fetch(c, context), context


@pytest.fixture()
def web():
    return Web()


def of(rows, benchmark):
    return {r.model: r for r in rows if r.benchmark == benchmark}


def test_vals(web):
    rows, context = web.fetch()
    r = of(rows, "vals-tax-agent-bench")["openai/gpt-6.3-astra"]
    assert (r.score, r.setting, r.rank, r.publisher, r.release) == (0.6125, "max", 6, "openai", "2026-12-11")
    assert r.source_url == "https://www.vals.ai/benchmarks/tax_agent_bench"
    assert of(rows, "vals-tax-agent-bench")["zai/glm-5.4"].publisher == "zhipuai"
    assert {r.benchmark for r in rows} == vals.BOARDS.keys() | set(vals.ARCHIVED.values())
    assert context.closed.keys() == set(vals.ARCHIVED.values())     # the words in a script do not close a board
    assert not context.failed and not context.reviews and not context.boards and context.upstream == "2026-12-31"
    checks.valid(best(rows), {r.benchmark for r in rows})
    assert set(web.pauses) == {1.0}     # one request a second


def test_robots_txt_is_followed(web):
    web.robots = ROBOTS + "Disallow: /benchmarks/cyber\n\nUser-agent: other\nDisallow: /\n"
    rows, context = web.fetch()
    assert context.failed == {"vals-cyber": "/benchmarks/cyber: not allowed by robots.txt"} and "/benchmarks/cyber" not in web.asked
    web.robots = "User-agent: a\nUser-agent: *\nDisallow: /\n"
    with pytest.raises(SourceError, match="robots.txt"):
        web.fetch()
    rules = vals.robots("User-agent: *\nDisallow: /a\nAllow: /a/b$\nDisallow: /*.json # tables\nDisallow:\n")
    assert [vals.allowed(rules, p) for p in ("/", "/a/b", "/a/bc", "/x/y.json")] == [True, True, False, False]


@pytest.mark.parametrize("change, why", [
    ({"license": None}, "does not state CC BY 4.0"),
    ({"license": "https://creativecommons.org/licenses/by-nc/4.0/"}, "by-nc"),
    ({"measured": "Recorded API cost"}, "measures 'Recorded API cost'"),
    ({"accuracy_label": "Term Pass Rate (%)"}, "Term Pass Rate"),
    ({"scores": {"openai/gpt-6.3-astra": {"accuracy": 1131.8}}}, "has 1131.8"),
    ({"scores": {"openai/gpt-6.3-astra": {"score": 50}}}, "no scores"),
    ({"scores": {"openai/gpt-6.3-astra": {"accuracy": "n/a"}}}, "TypeError"),
    ({"slug": "ioi"}, "the table is of ioi"),
])
def test_a_page_that_is_not_as_expected_fails_alone(web, change, why):
    web.boards["cyber"] = {**web.board("cyber", "1.1"), **{k: v for k, v in change.items() if k in ("license", "measured", "scores")}}
    web.boards["cyber"]["metadata"] |= {k: v for k, v in change.items() if k in ("accuracy_label", "slug")}
    web.boards["gpqa"]["license"] = None
    rows, context = web.fetch()
    assert why in context.failed.pop("vals-cyber")
    assert "CC BY" in context.failed.pop("vals-gpqa-diamond") and "vals-gpqa-diamond" not in context.closed
    assert not context.failed and not of(rows, "vals-cyber") and not of(rows, "vals-gpqa-diamond") and of(rows, "vals-ioi")


def test_closed_boards(web):
    web.boards["cyber"]["text"] = "Archived <b>Benchmark</b>"
    web.boards["ioi"]["text"] = "We no longer\nrun it on new models"
    web.boards["sage"]["metadata"]["archived"] = True
    web.boards["a2j"]["text"] = "Models no longer fail"
    del web.index["medcode"], web.index["hlab"], web.boards["hlab"]
    rows, context = web.fetch()
    assert context.closed.keys() - set(vals.ARCHIVED.values()) == {"vals-cyber", "vals-ioi", "vals-sage", "vals-medcode", "vals-hlab"}
    assert of(rows, "vals-cyber") and of(rows, "vals-medcode") and not context.failed    # hlab's page is gone: run.py keeps its rows


def test_a_board_the_site_has_is_read_once(web):
    rows, _ = web.fetch()
    web.asked.clear()
    again, context = web.fetch(last_good=rows)
    assert not [p for p in web.asked if p.split("/")[-1] in vals.ARCHIVED]
    assert not [r for r in again if r.benchmark in vals.ARCHIVED.values()] and not context.closed and not context.failed
    assert "/models/openai_gpt-6.3-astra" not in web.asked and "/models/zai_glm-5.4" in web.asked    # only one of them had a date
    assert of(again, "vals-ioi")["openai/gpt-6.3-astra"].release == "2026-12-11"


def test_another_version_is_another_board(web):
    rows, _ = web.fetch()
    web.boards["cyber"] = web.board("cyber", "1.2", benchmark="CyberBench v1.2")
    now, context = web.fetch(last_good=rows)
    board = context.boards["vals-cyber-v1-2"]
    assert (board.label, board.capability, board.harness) == ("CyberBench v1.2 (Vals AI)", "agentic-tool", "vals-ai")
    assert of(now, "vals-cyber-v1-2") and not of(now, "vals-cyber")
    assert context.closed == {"vals-cyber": "Vals AI replaced version 1.1 by 1.2"}
    web.boards["cyber"]["license"] = None       # a later failure keeps every version's rows, and closes none
    _, context = web.fetch(last_good=[*rows, *now])
    assert context.failed.keys() == {"vals-cyber", "vals-cyber-v1-2"} and not context.closed


def test_new_boards(web):
    def new(slug, version, **about):
        web.index[slug], web.boards[slug] = slug, web.board(slug, version, **about)
    new("terminal-bench-5", "5", family="terminal-bench-4-1")
    new("new_bench", "1")
    new("an_index", "1", industry="index")
    new("ratings", "1", measured="TrueSkill Rating")
    new("closed_one", "1", license=None)
    new("harnesses", "1", scores={f"openai/{h}": {"accuracy": 1, "harness": h} for h in "abc"})
    rows, context = web.fetch()
    assert {name: b.capability for name, b in context.boards.items()} == {"vals-terminal-bench-5": "agentic-terminal", "vals-new-bench-v1": "general"}
    assert context.reviews.keys() == {"Vals AI's an_index (an_index)", "Vals AI's ratings (ratings)", "Vals AI's closed_one (closed_one)",
                                      "Vals AI's harnesses (harnesses)"}
    assert not context.failed and of(rows, "vals-new-bench-v1")
    web.boards["new_bench"] = web.board("new_bench", "2")
    del web.index["terminal-bench-5"]
    _, context = web.fetch(last_good=rows)
    assert context.boards.keys() == {"vals-new-bench-v2"} and context.closed.keys() == {"vals-new-bench-v1", "vals-terminal-bench-5"}


def test_runs_that_are_not_the_models_own(web):
    web.boards["ioi"]["scores"] = {
        "openai/gpt-6-luna": {"accuracy": 50}, "decision/gpt-6-luna": {"accuracy": 90}, "decision/clef": {"accuracy": 91},
        "openai/gpt-6-sol::low": {"accuracy": 20}, "anthropic/claude-opus-5-5-range": {"accuracy": 10},
        "openai/gpt-5.4-2026-03-05-high": {"accuracy": 10}, "zai/glm-5.4": {"accuracy": 10, "harness": "Codex"},
        "xiaomi/mimo-v2.5": {"accuracy": 10, "compute_effort": "low"}, "thinkingmachines/inkling": {"accuracy": 10, "reasoning_effort": "0.99"}}
    rows = of(web.fetch()[0], "vals-ioi")
    assert rows.keys() == {"openai/gpt-6-luna", "decision/clef", "xiaomi/mimo-v2.5", "thinkingmachines/inkling"}
    assert rows["xiaomi/mimo-v2.5"].held and not rows["openai/gpt-6-luna"].held
    assert rows["thinkingmachines/inkling"].rank > vals.rank("xhigh") and rows["decision/clef"].publisher == ""


def test_thinking_run_the_site_has_already_is_not_added_twice(web):
    for slug in vals.ARCHIVED:
        web.boards[slug]["scores"] = {**TABLE, vals.HAIKU_THINKING: {"accuracy": 50}}
    rows, context = web.fetch()
    assert {r.benchmark for r in rows if r.model == vals.HAIKU_THINKING} == {"vibecodebench", "financeagentv2"}
    assert context.dropped["a run the site has already, under the plain model"] == 5


def test_index_has_to_be_there(web):
    web.index = {"ioi": "IOI"}
    with pytest.raises(SourceError, match="1 benchmarks on its index"):
        web.fetch()


def test_an_index_cut_short_closes_nothing(web):
    """Boards that are missing from the index by the dozen are a broken index, not closed boards."""
    rows, _ = web.fetch()
    index = dict(web.index)
    web.index = dict([*index.items()][:20])
    with pytest.raises(SourceError, match=f"{len(index) - 20} boards are gone at once"):
        web.fetch(last_good=rows)
    _, context = web.fetch(last_good=rows, accepted=True)
    assert len(context.closed) == len(index) - 20
    _, context = web.fetch(last_good=rows, was_closed=frozenset(context.closed))    # and every day after that
    assert len(context.closed) == len(index) - 20


def test_a_page_that_cannot_be_read_today_closes_no_board(web):
    rows, _ = web.fetch()
    del web.index["hlab"], web.index["ioi"], web.boards["ioi"]
    web.boards["hlab"]["license"] = None
    _, context = web.fetch(last_good=rows)
    assert context.failed.keys() == {"vals-hlab"} and context.closed.keys() == {"vals-ioi"}     # one is gone, the other may be back


def test_a_page_of_unclosed_tags_is_read_in_time():
    import time
    page = "<script " * 40_000 + "<" * 100_000
    start = time.monotonic()
    site = type("Site", (), {"get": lambda self, path: Web.linked(**{"@type": "Dataset", "license": vals.LICENSE, "isAccessibleForFree": True,
                             "variableMeasured": ["Accuracy"]}) + "&quot;benchmarkViewUrl&quot;:[0,&quot;/t&quot;]" + page if path != "/t"
                             else json.dumps({"metadata": {"slug": "x", "version": "1"}, "tasks": {"overall": TABLE}})})()
    assert len(vals.read(site, "x").scores) == 2 and time.monotonic() - start < 5


@pytest.fixture(scope="module")
def identity():
    return Identity(dict.fromkeys((r["model_slug"], r["model_name"]) for r in baseline_rows()), baseline.releases(BASELINE))


def test_vals_names(identity):
    table = identity._source("vals")
    assert not check_table(table, identity.names)
    slug = lambda name: identity.resolve(name, "vals").slug  # noqa: E731
    for name in ("deepseek/deepseek-v4.1-flash", "deepseek/deepseek-v4-pro", "alibaba/qwen3.8-max-0902", "decision/gpt-6-luna",
                 "amazon/ergo-1.0-2026-12-11", "fireworks/qwen3-235b-a22b", "mistralai/mistral-large-4-oss", "openai/astra-for-law"):
        assert slug(name) is None, name
    assert slug("openai/gpt-6-luna") == "gpt-6-luna" and slug("deepseek/deepseek-v4-pro-0813") == "deepseek-v4-pro"
    assert slug("anthropic/claude-opus-4-6") == "claude-opus-4-6" and slug("anthropic/claude-opus-4-6-thinking") == "claude-opus-4-6-thinking"
    # of two rows for one model, merge takes the higher effort
    assert slug("meta/muse_spark_1_3_max") == slug("meta/muse_spark_1_3") == "muse-spark-1-3" and vals.rank("max") > vals.rank("xhigh")


def test_a_new_model_is_made_with_its_release_date(identity):
    rows = [("vals", Row("kimi/kimi-k9", b, 0.5, vals.SITE, release="2027-01-01", publisher="moonshotai")) for b in ("vals-ioi", "vals-hlab")]
    made = identity.create(rows, [], True, "", DAY)
    assert (made["slug"], made["name"], made["release"], made["release_basis"]) == ("kimi-k9", "Kimi K9", "2027-01-01", "")
