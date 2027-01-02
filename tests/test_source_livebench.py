"""LiveBench 2.0: offline, on small made-up files."""
import pytest

from benchgap.sources import livebench
from benchgap.sources.identity import Identity
from benchgap.sources.rows import SourceError
from test_source_owners import run

HEAD = "model,long_agentic,reasoning,coding,browser,data_analysis,research,design"
INDEX = '<title>LiveBench 2.0 - A benchmark</title><script defer="defer" src="./static/js/main.58ac.js"></script>'
# the older kind of releases has dates with hyphens, and the list is used again after it
SCRIPT = 'x=["2026-01-08"],Yt=["20261014","20261216","20261106"],Jt=a?[...Yt]:Yt,n=["20261",2]'


def site(*lines, head=HEAD, index=INDEX, script=SCRIPT):
    return index.encode(), script.encode(), "\n".join([head, *lines, ""]).encode()


def test_livebench():
    rows, context, asked = run(livebench, *site("gpt-7,80.5,92.1,88,97.4,84.9,93.4,0.0", "claude-fable-5.2,n/a,88.8,,86.9,81.5,94.5,86.5"))
    got = {(r.model, r.benchmark): r for r in rows}
    assert len(got) == 12 and context.dropped == {"no score yet, or left out on purpose": 2}
    top = got["gpt-7", "livebench-long-agentic"]
    assert (top.score, top.setting, top.run_date, top.held) == (0.805, "highest effort", "2026-12-16", "")
    assert got["gpt-7", "livebench-design"].score == 0 and not got["gpt-7", "livebench-design"].held
    assert got["claude-fable-5.2", "livebench-browser"].setting == "xhigh"
    assert context.upstream == "20261216" and not context.reviews       # the newest, not the last of the list
    assert asked == [livebench.PAGE, f"{livebench.PAGE}static/js/main.58ac.js", f"{livebench.PAGE}data/20261216/table.csv"]


def test_livebench_holds_a_model_that_cannot_see_the_browser():
    rows, _, _ = run(livebench, *site("ergo-1.0,43.9,87.7,65.6,0.0,79.1,81.7,72.9"))
    assert [r.benchmark for r in rows if r.held] == ["livebench-browser"]


def test_livebench_reports_a_new_suite():
    rows, context, _ = run(livebench, *site("gpt-7,80,92,88,97,84,93,83,50", head=HEAD + ",video"))
    assert len(rows) == 7 and context.reviews.keys() == {"LiveBench's suite video"}


@pytest.mark.parametrize("change, why", [
    ({"index": INDEX.replace("2.0", "3.0")}, "not LiveBench 2.0"),
    ({"index": INDEX.replace("main.58ac", "app")}, "script is not where"),
    ({"script": "Yt=[]"}, "0 lists"),
    ({"script": SCRIPT + ',Zt=["20270101"]'}, "2 lists"),
    ({"script": 'Yt=["20271399"]'}, "not the date"),
    ({"script": 'Yt=["20991231"]'}, "not the date"),
    ({"head": HEAD.replace("coding", "code")}, "expected suites"),
])
def test_livebench_layout(change, why):
    with pytest.raises(SourceError, match=why):
        run(livebench, *site("gpt-7,80,92,88,97,84,93,83", **change))


@pytest.mark.parametrize("line, why", [
    ("gpt-7,80,92,88,97,84,93,183", "not a percentage"),
    ("gpt-7,80,92,88", "cannot be read"),
    ("gpt-7,80,92,88,97,84,93,83,1", "cannot be read"),
    ("gpt-7,.8,.92,.88,.97,.84,.93,.83", "fractions now"),
    ("gpt-7,80,92,88,97,84,93,83\ngpt-7,80,92,88,97,84,93,83", "twice"),
])
def test_livebench_failures(line, why):
    with pytest.raises(SourceError, match=why):
        run(livebench, *site(line))


def test_livebench_names():
    slugs = ("mistral-large-4", "muse-glimmer-1-5-30b", "nemotron-3-5-super-vl-120b-a12b", "nemotron-3-5-super-vl-120b-a12b-nvfp4")
    resolve = lambda name: Identity([(s, s) for s in slugs]).resolve(name, "livebench")  # noqa: E731
    assert resolve("nemotron-super-vl-3.5").slug == slugs[2] and resolve("nemotron-super-vl-3.5-nvfp4").slug == slugs[3]
    assert resolve("mistral-large-4").slug == slugs[0]
    assert {resolve(n).status for n in ("mistral-large-4-0", "muse-glimmer-1.5")} == {"denied"}
