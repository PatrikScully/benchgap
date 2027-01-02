"""The adapter of SEC-bench Pro (benchgap.sources.secbenchpro), on small made-up files."""
import pytest

from benchgap.sources import secbenchpro
from benchgap.sources.rows import SourceError, best
from test_source_owners import run

YAML = """\
website_title: SEC-bench Pro
target_tabs:
  - name: overall
    instances: 344

provider_reported_results:
  '260505':
    # a comment
    - provider: OpenAI
      backend: OpenAI
      source_url: https://example.org/gpt-7.pdf#page=19
      models:
        - {name: GPT-7, pass_at_1: 91.44}
        - {name: "GPT-5", pass_at_1: 99}
    - provider: AWS continuum
      source_snapshot: '260617'
      models:
        - name: Opus 7
          agent: AWS Continuum
          effort: max
          show_agent: true
          solved_by_project: {v8: 80, firefox: 51}
        - name: Opus 7
          agent: Claude Code
          effort: max
          provider: Anthropic
          solved_by_project: {v8: 72, firefox: 46}
  '260617':
    - provider: OpenAI
      models:
        - {name: GPT-8, pass_at_1: 10}

leaderboards:
  - display_name: Overall
"""


def own(*runs, v8=103):
    sizes = {"overall": 80 + v8, "v8": v8, "firefox": 80}
    boards = [{"name": n, "instances": size, "results": list(runs) if n == "overall" else []} for n, size in sizes.items()]
    return {"default_version": "260505", "snapshots": {"260505": {"leaderboards": boards}, "260617": {}}}


def result(model="GPT-5", resolved=46.4, solved=85, org="OpenAI", effort="xhigh", total=183):
    return {"agent": "Codex", "model": model, "effort": effort, "org": org, "resolved": resolved, "date": "2026-06-17",
            "score_modes": {"headline": {"solved": solved, "total": total}}}


def test_scores():
    rows, context, asked = run(secbenchpro, YAML.encode(), own(result()))
    assert [url.rsplit("/", 1)[1] for url in asked] == ["leaderboards.yaml", "results.json"]
    opus, gpt5, gpt7 = best(rows)
    assert (gpt7.model, gpt7.score, gpt7.publisher, gpt7.tier) == ("GPT-7", 0.9144, "OpenAI", "vendor-reported")
    assert gpt7.setting == "effort not stated, harness not stated" and gpt7.source_url == "https://sec-bench.github.io/"
    assert (opus.model, opus.score, opus.publisher, opus.tier) == ("Claude Opus 7", 0.644809, "Anthropic", "vendor-reported")
    assert opus.setting == "max, Claude Code"
    assert (gpt5.score, gpt5.tier, gpt5.run_date) == (0.464, "independent", "2026-06-17")     # the authors' run first, even if lower
    assert context.dropped == {"a product around a model, not the model": 1} and context.upstream == "v1 v1"


@pytest.mark.parametrize("old, new, why", [
    ("provider_reported_results:", "reported:", "0 times provider_reported_results"),
    ("  '260505':", "  '260606':", "0 times 260505"),
    ("  '260617':", "  '260505':", "2 times 260505"),
    ("pass_at_1: 91.44", "pass_at_1: 914.4", "not a percentage"),
    ("pass_at_1: 91.44", "pass_at_1: .nan", "not a number"),
    ("pass_at_1: 91.44", "pass_at_5: 91.44", "pass_at_5"),
    (", pass_at_1: 91.44", "", "no score, or two"),
    ("{name: GPT-7, ", "{", "without a provider, models or their names"),
    ("{name: GPT-7, pass_at_1: 91.44}", "{name: GPT-7, pass_at_1: 91.44", "GPT-7"),
    ("{name: GPT-7, pass_at_1: 91.44}", "{name: GPT-7, pass_at_1: [91.44]}", "91.44"),
    ("{name: GPT-7, pass_at_1: 91.44}", "*gpt7", "gpt7"),
    ("      backend: OpenAI", "      backend: &openai OpenAI", "&openai"),
    ("      backend: OpenAI", "      backend: |", "the value"),
    ("      backend: OpenAI", "      harness: Codex", "harness: Codex"),
    ("      backend: OpenAI", "       backend: OpenAI", "backend: OpenAI"),
    ("      backend: OpenAI", "      provider: OpenAI", "provider: OpenAI"),
    ("          effort: max\n          provider", "          effort: 11\n          provider", "effort '11'"),
    ("firefox: 46}", "linux: 46}", "solved tasks of v8, linux"),
    ("firefox: 46}", "firefox: 81}", "tasks solved"),
])
def test_an_unexpected_yaml_is_refused(old, new, why):
    assert old in YAML
    with pytest.raises(SourceError, match=why):
        run(secbenchpro, YAML.replace(old, new, 1).encode(), own(result()))


@pytest.mark.parametrize("body, why", [
    (own(result(), v8=104), "other tasks"),
    (own(result(resolved=0.464)), "not 85 of 183"),
    (own(result(total=181)), "not 85 of 183"),
    (own(result(effort="ultra")), "effort 'ultra'"),
    ({"snapshots": {"260617": {}}}, "no version 260505"),
])
def test_unexpected_results_are_refused(body, why):
    with pytest.raises(SourceError, match=why):
        run(secbenchpro, YAML.encode(), body)


def test_fractions_are_refused():
    yaml = YAML.replace("91.44", "0.9144").replace("99", "0.99").replace("v8: 72, firefox: 46", "v8: 0, firefox: 0")
    with pytest.raises(SourceError, match="fractions now"):
        run(secbenchpro, yaml.encode(), own(result(resolved=0, solved=0)))
