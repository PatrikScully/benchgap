"""The adapter of ExtractBench (benchgap.sources.extractbench), on small made-up files."""
import pytest

from benchgap.sources import checks, extractbench as eb
from benchgap.sources.rows import Context, best
from test_sources import DAY, Answer, client

PRO_HEAD = "Provider,Category,Pipeline,Reasoning,include_in_rankings,Challenge,Documents,Perfect_Documents@30m,Perfect_Documents@3h"
HEAD = "Provider,Category,Pipeline,Reasoning,include_in_rankings,Overall,Short,Medium,Long"
PRO_LINE = "Codex GPT-6 Astra,Coding Agents,codex_astra,xhigh,true,all,100,59.0,60.0"


def line(provider, score=90, category="Coding Agents", pipeline="p", effort="low", ranked="true"):
    return f"{provider},{category},{pipeline},{effort},{ranked},{score},{score},{score},{score}"


def fetch(pro=(PRO_LINE,), first=(line("Codex (GPT-6 Sol)"),), pro_head=PRO_HEAD, head=HEAD):
    c, _, _ = client(*(Answer(("\n".join([h, *lines]) + "\n").encode(), {"ETag": f'W/"{h[-3:]}"'})
                       for h, lines in ((pro_head, pro), (head, first))))
    context = Context(today=DAY)
    return eb.fetch(c, context), context


def test_scores():
    rows, context = fetch(
        pro=(PRO_LINE, "Codex GPT-6 Astra,Coding Agents,codex_astra,xhigh,true,charts_and_maps,25,80.0,80.0",
             "Codex GPT-6.1 Terra Low,Coding Agents,t1,low,true,all,100,11,11",
             "Codex GPT-6.1 Terra Medium,Coding Agents,t2,medium,true,all,100,27,27"),
        first=("Claude Code (Opus 5.5),Coding Agents,p,medium,true,95.97718,97.67,94.14,83.6464",))
    checks.valid(rows, eb.CONTINUES | eb.BOARDS.keys())
    # the 30-minute score of all documents, and the best effort of a model
    assert {(r.benchmark, r.model, r.score, r.setting) for r in best(rows)} == {
        (eb.PRO, "GPT-6 Astra", 0.59, "reasoning xhigh, Codex"), (eb.PRO, "GPT-6.1 Terra", 0.27, "reasoning medium, Codex"),
        (eb.FIRST, "Claude Opus 5.5", 0.959772, "reasoning medium, Claude Code")}
    assert {r.source_url.rsplit("/", 1)[1] for r in rows} == {"leaderboard-pro.csv", "leaderboard.csv"}
    assert not context.failed and not context.reviews and not context.dropped


@pytest.mark.parametrize("provider, effort, want", [
    ("Claude Code Sonnet 5.5", "medium", ("Claude Sonnet 5.5", "Claude Code", "Anthropic")),
    ("Gemini CLI (Gemini 4 Argon Medium)", "medium", ("Gemini 4 Argon", "Gemini CLI", "")),
    ("CodeBuddy Code (Tencent Hy4 Flash)", "default", ("Hy4 Flash", "CodeBuddy Code", "Tencent")),
    ("Muse Code (Ember 1.1)", "xhigh", ("Muse Ember 1.1", "Muse Code", "Meta")),
    ("Codex (DeepSeek V5)", "high", ("DeepSeek V5", "Codex", "")),
    ("Claude Code (Opus 4.8 No-Evidence)", "high", ("Claude Opus 4.8 No-Evidence", "Claude Code", "Anthropic")),  # another setting
    ("OpenAI GPT-6 Astra", "low", ("GPT-6 Astra", "", "OpenAI")),
    ("Mistral Medium", "medium", ("Mistral Medium", "", "")),       # its name, not its effort
])
def test_names(provider, effort, want):
    assert eb.split(provider, effort) == want


def test_left_out():
    rows, context = fetch(first=(
        line("Codex (GPT-6 Sol)"), line("Reducto Extract", category="Specialized APIs", effort=""),
        line("NuExtract3", category="OSS"), line("KYNEX (GPT-5.5)"), line("Codex (GPT-5.5)", ranked="false"),
        line("Qwen3.8 27B", category="OSS", pipeline="qwen3_8_27b_fp8_vllm_extract"),
        line("pi (Hy4)"), line("Foo", category="Robots")))
    assert [r.model for r in rows if r.benchmark == eb.FIRST] == ["GPT-6 Sol"]
    assert sum(context.dropped.values()) == 7
    assert [*context.reviews] == ["ExtractBench's agent 'pi (Hy4)'", "ExtractBench's category 'Robots'"]


@pytest.mark.parametrize("bad", [
    dict(pro_head="Provider,Score"),
    dict(pro=()),
    dict(pro=(PRO_LINE.replace("100", "120"),)),        # more documents
    dict(pro=(PRO_LINE.replace("59.0", "59.5"),)),      # not a share of 100 documents
    dict(pro=(PRO_LINE.replace("59.0", "0.59"),)),
    dict(pro=(PRO_LINE.replace("59.0", "1"),)),         # only fractions
    dict(pro=(PRO_LINE.replace("59.0", "101"),)),
    dict(pro=(PRO_LINE.replace("59.0", "nan"),)),
    dict(pro=(PRO_LINE.replace("59.0", ""),)),
    dict(pro=(PRO_LINE.replace("true", "yes"),)),
    dict(pro=("Codex GPT-6 Astra,Coding Agents",)),     # cut off
])
def test_a_changed_pro_file_fails_alone(bad):
    rows, context = fetch(**bad)
    assert context.failed.keys() == {eb.PRO} and {r.benchmark for r in rows} == {eb.FIRST}


@pytest.mark.parametrize("bad", [
    dict(head=HEAD.replace("Overall", "Overall@30m")),
    dict(first=(line("Codex (GPT-6 Sol)", 0.9),)),                                  # fractions
    dict(first=("Codex (GPT-6 Sol),Coding Agents,p,low,true,90,95,90,80",)),        # another mix of documents
])
def test_a_changed_first_file_fails_alone(bad):
    rows, context = fetch(**bad)
    assert context.failed.keys() == {eb.FIRST} and {r.benchmark for r in rows} == {eb.PRO}
