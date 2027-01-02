"""The adapter of MMMU-Pro (benchgap.sources.mmmu), on small made-up files."""
import pytest

from benchgap.sources import mmmu
from benchgap.sources.identity import Identity
from benchgap.sources.rows import SourceError
from test_source_owners import run


def entry(name, overall=None, link="https://maker.example/", kind="proprietary", source="author", **halves):
    pro = {k: v for k, v in {"overall": overall, "source": source, **halves}.items() if v}
    return {"info": {"name": name, "type": kind, "link": link}, "pro": pro}


def file(*entries):
    return {"leaderboardData": list(entries)}


OPENAI, CLAUDE = "https://openai.com/index/x/", "https://www.anthropic.com/news/x"


def test_scores():
    rows, context, _ = run(mmmu, file(
        entry("Human Expert (High)", "85.4", kind="human_expert"), {"info": {"name": "Old", "type": "open_source"}, "validation": {"overall": "60"}},
        entry("GPT-7 w/o tools", "83.0", OPENAI), entry("GPT-7 w/ tools", "84.6", OPENAI), entry("GPT-7 mini w/ Python", "78.0", OPENAI),
        entry("GPT-6 (Max)", None, OPENAI, vision="85.5"), entry("LLaVA", "51.9", source=None, vision="49.7", original="54.0")))
    got = {(r.model, r.benchmark): (r.score, r.setting, r.tier) for r in rows}
    assert got == {
        ("GPT-7", "mmmu-pro"): (0.83, "w/o tools", "vendor-reported"), ("GPT-7", "mmmu-pro-python"): (0.846, "w/ tools", "vendor-reported"),
        ("GPT-7 mini", "mmmu-pro-python"): (0.78, "w/ Python", "vendor-reported"),
        ("LLaVA", "mmmu-pro"): (0.519, "", "independent"),      # the team's own run
    }
    assert not any(r.held for r in rows)
    assert context.dropped == {"only the vision or the standard half of MMMU-Pro": 1} and context.upstream == "v1"


def test_a_row_that_does_not_tell_of_tools_is_held():
    rows, _, _ = run(mmmu, file(
        entry("GPT-5.1 Thinking", "79.0", OPENAI), entry("Claude Opus 4.5", "73.9", CLAUDE), entry("o3", "76.4", OPENAI),
        entry("GPT-4o (0513)", "51.9", OPENAI, source=None), entry("Gemini 3.0 Pro", "81.0")))
    assert [r.model for r in rows if r.held] == ["GPT-5.1 Thinking", "Claude Opus 4.5"]


def test_names():
    models = Identity([("gpt-5", "GPT-5"), ("gpt-5-2", "GPT-5.2"), ("claude-3-5-sonnet", "Claude 3.5 Sonnet"), ("gemini-3-pro", "Gemini 3 Pro")])
    resolve = lambda name: models.resolve(name, mmmu.ID).slug  # noqa: E731
    assert [resolve(n) for n in ("GPT-5 w/ thinking", "GPT-5.2 Thinking", "Gemini 3.0 Pro")] == ["gpt-5", "gpt-5-2", "gemini-3-pro"]
    assert not any(map(resolve, ("GPT-5 w/o thinking", "Claude 3.5 Sonnet", "Gemini 3.0 Deep-Think")))


@pytest.mark.parametrize("body, why", [
    (entry("GPT-7", "0.83"), "fractions"),
    (entry("GPT-7", "830"), "not a percentage"),
    (entry("GPT-7", "83.0", source="someone"), "someone"),
    (entry("GPT-7", "49.7", vision="49.7", original="54.0"), "mean of its two halves"),
])
def test_failures(body, why):
    with pytest.raises(SourceError, match=why):
        run(mmmu, file(body))
