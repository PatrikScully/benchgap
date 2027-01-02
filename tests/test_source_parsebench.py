"""The adapter of ParseBench (benchgap.sources.parsebench), on small made-up files."""
import pytest

from benchgap.sources import checks, parsebench as pb
from benchgap.sources.rows import Context, best
from test_sources import DAY, Answer, client

KNOWN = {"GPT-6-Luna", "Claude-Opus-5.5", "Qwen3.8-27B", "PaddleOCR-VL-1.8", "Claude-Haiku-4.5-Thinking"}
V1, V2 = "parse-bench-llama-index", "parsebench"


def table(*lines, head="Provider,Category,Overall,Verified"):
    return "\n".join([head, *lines]) + "\n"


def fetch(v1=table("OpenAI GPT-6 Luna,VLM - Proprietary,60,yes"), v2=table("GPT-6 luna,Vision Models,75.22,yes")):
    c, _, _ = client(*(Answer(x.encode(), {"ETag": f'W/"{i}"'}) if isinstance(x, str) else x for i, x in enumerate((v1, v2))))
    context = Context(today=DAY, resolve=lambda name: name.lower() if name.lower() in {k.lower() for k in KNOWN} else None)
    return pb.fetch(c, context), context


def test_scores():
    rows, context = fetch(v1=table(
        "OpenAI GPT-6 Luna (Reasoning Low),VLM - Proprietary,58.02,yes", "OpenAI GPT-6 Luna (Reasoning XHigh),VLM - Proprietary,63.08,yes",
        "OpenAI GPT-6 Luna (Reasoning Max),VLM - Proprietary,62,yes", "OpenAI GPT-6 Luna,VLM - Proprietary,70,no"))
    checks.valid(rows, pb.CONTINUES)
    top = {r.benchmark: r for r in best(rows)}
    # the best run, whatever its effort, but never an unverified one; the two releases apart
    assert (top[V1].model, top[V1].score, top[V1].setting, top[V1].publisher) == ("GPT-6-Luna", 0.6308, "Reasoning XHigh", "OpenAI")
    assert (top[V2].score, top[V2].publisher) == (0.7522, "")
    assert top[V1].source_url.endswith("/leaderboard.csv") and top[V2].source_url.endswith("/leaderboard-v2.csv")
    assert context.dropped == {"not verified: its outputs are not published": 1} and context.upstream == "0 1"


@pytest.mark.parametrize("provider, name, setting", [
    ("Anthropic Opus 5.5 (Effort High)", "Claude-Opus-5.5", "Effort High"),
    ("Claude Opus 5.5", "Claude-Opus-5.5", ""),
    ("Muse Ember 1.1 (high)", "Muse-Ember-1.1", "high"),
    ("Qwen 3.8 27B (Thinking)", "Qwen3.8-27B", "Thinking"),             # one model of the site
    ("Anthropic Haiku 4.5 (Thinking)", "Claude-Haiku-4.5-Thinking", "Thinking"),    # two of them
    ("Anthropic Haiku 4.5 (Disable Thinking)", "Claude-Haiku-4.5-Disable-Thinking", "Disable Thinking"),
    ("Claude Opus 5.5 (KDL pipeline)", "Claude-Opus-5.5-KDL-pipeline", "KDL pipeline"),     # not the model alone
])
def test_names(provider, name, setting):
    context = Context(today=DAY, resolve=lambda n: n if n in KNOWN else None)
    assert pb.split(provider, context)[:2] == (name, setting)


def test_products_are_left_out():
    rows, context = fetch(v2=table(
        "Reducto,Document Parsers,85,yes", "dots.mocr,Open Weight,64,yes", "PaddleOCR-VL 1.8,Open Weight,74.4,yes",
        "Foo 9B,Robots,50,yes", "Qwen4 9B,Open Weight,,yes"))
    assert [r.model for r in rows if r.benchmark == V2] == ["PaddleOCR-VL-1.8"]      # the site has this one
    assert sum(context.dropped.values()) == 4 and [*context.reviews] == ["ParseBench's category 'Robots'"]


@pytest.mark.parametrize("bad", [
    table("x,Open Weight,101,yes"), table("x,Open Weight,n/a,yes"), table("x,Open Weight,nan,yes"), table("x,5", head="Provider,Score"),
    "", "<html>try again later</html>", Answer(b"\xff\xfe\x00"),
])
def test_one_bad_file_does_not_stop_the_other(bad):
    rows, context = fetch(v1=bad)
    assert context.failed.keys() == {V1} and {r.benchmark for r in rows} == {V2}
