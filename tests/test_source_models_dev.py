"""The models.dev adapter, on a small archive like GitHub's."""
import io
import json
import tarfile

import pytest

from benchgap.sources import baseline, checks, models_dev, registry
from benchgap.sources.identity import Identity, check_table
from benchgap.sources.rows import Context, Row, SourceError, best
from test_sources import BASELINE, Answer, baseline_rows, client, http_error

COMMIT = "ab" * 20
OPENAI = "https://openai.com/index/gpt-7/"
CARD = "https://huggingface.co/Qwen/Qwen5"


def entry(name, score, source=OPENAI, **more):
    return {"name": name, "score": score, "source": source, "metric": "accuracy", **more}


def toml(entries, release="2026-10-01", name="A Model"):
    lines = [f'name = "{name}"', f'release_date = "{release}"']
    for e in entries:
        lines += ["[[benchmarks]]", *(f"{k} = {json.dumps(v, ensure_ascii=False)}" for k, v in e.items() if v is not None)]
    return "\n".join(lines)


def archive(models, commit=COMMIT, extra=()):
    """models: 'lab/model' -> a list of entries, or the file's text."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz", format=tarfile.PAX_FORMAT, pax_headers={"comment": commit}) as tar:
        for model, x in models.items():
            data = (x if isinstance(x, str) else toml(x)).encode()
            member = tarfile.TarInfo(f"models.dev-dev/models/{model}.toml")
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
        for member in extra:
            tar.addfile(member)
    return buf.getvalue()


@pytest.fixture(autouse=True)
def small(monkeypatch):
    monkeypatch.setattr(models_dev, "MIN_FILES", 1)
    monkeypatch.setattr(models_dev, "MIN_ENTRIES", 1)


def fetch(models, *cards, **context):
    c, asked, _ = client(Answer(archive(models)), *cards, tries=1)
    context = Context(today="2027-01-01", **context)
    rows = models_dev.fetch(c, context)
    checks.valid(best(rows), {r["benchmark"] for r in baseline_rows()})
    context.asked = [r.full_url for r in asked[1:]]
    return rows, context


def one(name, score=50, source=OPENAI, **more):
    """The benchmark and the row of one entry, or None and why it is left out."""
    rows, context = fetch({"openai/gpt-7": [entry(name, score, source, **more)]})
    return (rows[0].benchmark, rows[0]) if rows else (None, [*context.dropped, *context.reviews])


def test_registry_entry():
    s = registry()[models_dev.ID]
    assert s["enabled"] and s["tier"] == "vendor-reported" and s["license"] == "MIT" and not models_dev.CONTINUES


def test_a_row():
    rows, context = fetch({"openai/gpt-7": toml([entry("GPQA Diamond", 91.25, variant="max effort", date="2026-10-02", harness="simple")],
                                                name="GPT-7"), "openai/gpt-old": toml([], "2024-05")})
    assert rows == [Row("openai/gpt-7", "gpqa-diamond", 0.9125, OPENAI, 6, "max effort ; simple", "2026-10-02",
                        "GPT-7", "2026-10-01", "openai")]
    assert context.upstream == COMMIT
    assert [(m.model, m.release) for m in context.models] == [("openai/gpt-7", "2026-10-01"), ("openai/gpt-old", "")]


@pytest.mark.parametrize("score, fraction", [(0, 0.0), (0.3, 0.003), (1, 0.01), (1.82, 0.0182), (100, 1.0)])
def test_scores_are_always_percentages(score, fraction):
    assert one("DeepSWE", score)[1].score == fraction


@pytest.mark.parametrize("score, why", [(101, "gpt-7 on deepswe"), (-1, "gpt-7 on deepswe"), ("60", "no name, source or number"),
                                        (True, "no name, source or number")])
def test_bad_scores(score, why):
    benchmark, reasons = one("DeepSWE", score)
    assert benchmark is None and any(why in r for r in reasons)


@pytest.mark.parametrize("name, more, site", [
    ("Humanity's Last Exam", {}, "hle"),
    ("Humanity's Last Exam", {"variant": "with tools"}, "hlewithtools"),
    ("Humanity's Last Exam", {"variant": "without tools, high"}, "hlenotools"),
    ("Humanity’s Last Exam", {"dataset": "text-only subset"}, "hlenotools"),
    ("Humanity's Last Exam", {"dataset": "text-only", "variant": "w/ tools"}, "hlewithtools"),
    ("MMMU-Pro", {"variant": "no tools"}, "mmmu-pro"),
    ("MMMU-Pro", {"variant": "with Python"}, "mmmu-pro-python"),
    ("CharXiv Reasoning", {"variant": "no tools"}, "charxiv-no-tools"),
    ("CharXiv Reasoning", {"variant": "with tools"}, "charxiv"),
    ("Terminal-Bench 2.1", {}, "terminal-bench#terminal-bench-2-1"),
    ("Terminal-Bench", {"version": "v2.0"}, "terminal-bench#terminal-bench-2-0"),
    ("Terminal-Bench", {"version": "4.0"}, "terminal-bench"),
    ("Terminal-Bench", {"version": "4.1"}, None),
    ("Terminal-Bench", {}, None),
    ("SWE-Bench Pro", {"version": "2"}, None),
    ("SWE-Bench Pro", {"dataset": "731 tasks"}, None),
    ("FrontierMath", {"version": "2", "dataset": "Tier 4"}, "frontiermathv2tier4"),
    ("FrontierMath", {}, None),
    ("FrontierCode", {"version": "1.1", "dataset": "Extended"}, "frontiercode11extended"),
    ("FrontierCode", {"version": "1.1", "dataset": "Main"}, "frontiercode"),
    ("HMMT", {"version": "February 2026"}, "hmmtfeb2026"),
    ("AIME 2026", {}, "aime2026"),
    ("AIME 2025", {}, None),
    ("OSWorld", {"version": "2.1", "metric": "partial score"}, "osworld-2-1"),
    ("OSWorld", {"version": "2.1", "metric": "offline subset"}, "osworld-2-1-offline"),
    ("OSWorld", {"version": "2.1", "metric": "binary completion rate"}, None),
    ("ZeroBench", {"metric": "pass@5", "variant": "with tools"}, "zerobench-python"),
    ("ZeroBench", {"metric": "avg@5"}, None),
    ("GPQA Diamond", {"metric": "pass@5"}, None),
    ("Agents' Last Exam", {"metric": "pass@1"}, None),
    ("Agents' Last Exam", {"metric": "score"}, "agentslastexam"),
    ("DeepSWE", {"variant": "offline"}, None),
    ("DeepSWE", {"metric": "Elo"}, None),
    ("ProgramBench", {"metric": "almost solved"}, None),
    ("tau²-Bench Telecom", {}, None),       # the site's is mostly Artificial Analysis's
    ("CritPt", {}, None),
])
def test_benchmarks(name, more, site):
    assert one(name, **more)[0] == site


def test_every_benchmark_is_the_sites():
    frozen = {r["benchmark"] for r in baseline_rows()}
    sites = {b for versions in [*models_dev.BENCHMARKS.values(), *models_dev.SUBSETS.values()] for b in versions.values()}
    sites |= {*models_dev.WITH_TOOLS.values(), *models_dev.NO_TOOLS.values(), *models_dev.AA_COLUMN, *models_dev.UNPROVEN}
    assert sites <= frozen
    columns = set(models_dev.AA_COLUMN.values())
    assert baseline.artificial_analysis(columns) == columns
    assert not (models_dev.AGGREGATORS | models_dev.OTHER_BOARDS) & {p for pages in models_dev.MAKERS.values() for p in pages}


def test_new_metrics_and_benchmarks_are_reported():
    _, reasons = one("DeepSWE", metric="logits")
    assert reasons == ["metric 'logits' of deepswe"]
    new = {f"openai/gpt-{i}": [entry("NewBench 3", 50), entry("GDP.pdf", 20)] for i in range(5)}
    rows, context = fetch(new)
    assert not rows and context.reviews == {"benchmark newbench 3": "5 models have it, reported by their makers"}


@pytest.mark.parametrize("url, why", [
    ("https://www.openai.com/index/x", ""),
    ("https://deploymentsafety.openai.com/x", ""),
    ("http://openai.com/index/x", "from a page without https"),
    ("https://openai.com.evil.example/x", "scores from openai.com.evil.example"),
    ("https://openai.com@evil.example/x", "scores from evil.example"),
    ("https://www.anthropic.com/news/x", "reported by another lab"),
    ("https://huggingface.co/Qwen/Qwen5", "reported by another lab"),
    ("https://huggingface.co/someone/gpt-7", "scores from huggingface.co/someone"),
    ("https://openrouter.ai/x", "from an aggregator"),
    ("https://benchlm.ai/x", "from an aggregator"),
    ("https://epoch.ai/benchmarks", "from a board's own site"),
    ("https://www.tbench.ai/leaderboard", "from a board's own site"),
])
def test_only_the_makers_pages_count(url, why):
    assert models_dev.reporter("openai", url) == why


def test_unknown_page_goes_to_review():
    benchmark, reasons = one("DeepSWE", source="https://gpt7.example/blog")
    assert benchmark is None and reasons == ["from an unknown page", "openai: scores from gpt7.example"]
    assert one("Some Bench", source="https://gpt7.example/blog")[1] == ["from an unknown page"]


@pytest.mark.parametrize("more", [
    {"variant": "Artificial Analysis run"}, {"harness": "AA"}, {"dataset": "hard-aa"}, {"name": "DeepSWE-AA"},
    {"source": "https://artificialanalysis.ai/models"}, {"source": "https://openai.com/artificial-analysis"},
])
def test_nothing_of_artificial_analysis(more):
    rows, context = fetch({"openai/gpt-7": [{**entry("DeepSWE", 50), **more}]})
    assert not rows and context.dropped == {"Artificial Analysis's": 1} and not context.reviews


def test_decision_index_run_is_another_test():
    assert one("GPQA Diamond", variant="NVFP4; Decision Index 0.4.1")[0] is None


def test_which_of_several():
    def score(*entries):
        rows, _ = fetch({"openai/gpt-7": list(entries)})
        return best(rows)[0].score
    assert score(entry("HLE Verified", 40, variant="high"), entry("HLE Verified", 42, variant="max")) == 0.42
    hle = "Humanity's Last Exam"
    assert score(entry(hle, 44, dataset="text-only", variant="no tools"), entry(hle, 42.6, variant="no tools")) == 0.426
    assert score(entry("LVBench", 87.8, variant="agentic"), entry("LVBench", 87.1)) == 0.871
    assert score(entry("Terminal-Bench 2.1", 80, harness="own"), entry("Terminal-Bench 2.1", 70, harness="Terminus 2")) == 0.7


def test_vague_hle_is_left_out():
    hle = "Humanity's Last Exam"
    rows, _ = fetch({"openai/gpt-7": [entry(hle, 40), entry(hle, 50, variant="with tools")], "openai/gpt-8": [entry(hle, 60)]})
    assert {(r.model, r.benchmark) for r in rows} == {("openai/gpt-7", "hlewithtools"), ("openai/gpt-8", "hle")}
    rows, _ = fetch({"openai/gpt-7": [entry(hle, 40)]}, resolve=lambda n: "gpt-7", baseline={("gpt-7", "hlenotools"): 0.4})
    assert not rows


def test_versions_after_the_rules():
    model = lambda release, name="DeepSWE", **more: {"openai/gpt-7": toml([entry(name, 60, **more)], release)}  # noqa: E731
    assert not fetch(model("2026-12-31"))[0][0].held
    assert fetch(model("2027-01-01"))[0][0].held == "which version of DeepSWE?"
    assert not fetch(model("2027-01-01", version="1.1"))[0][0].held
    assert fetch(model("2026-10-01", "AutomationBench", version="1.5"))[0][0].held


@pytest.mark.parametrize("name, version", [("SWE-Marathon", "1.1"), ("AutomationBench", "1.0.6")])
def test_an_old_version_is_never_added_to_the_new_ones_column(name, version):
    """GLM-5.2's 13.0% names no version, and is of June: the site's column has 1.1, GLM-5.3's of August."""
    model = {"zhipuai/glm-5.2": toml([entry(name, 13, "https://z.ai/blog/glm-5.2")], "2026-06-16")}
    (r,), _ = fetch(model)
    assert r.held == f"which version of {name}?"
    (r,), _ = fetch({"zhipuai/glm-5.2": toml([entry(name, 19.4, "https://z.ai/blog/glm-5.3", version=version)], "2026-06-16")})
    assert not r.held
    (r,), _ = fetch(model, resolve=lambda n: "glm-5-2", baseline={("glm-5-2", r.benchmark): 0.13})
    assert not r.held       # only compared with the site's


@pytest.mark.parametrize("name", ["ProgramBench", "Agents' Last Exam"])
@pytest.mark.parametrize("metric", ["score", "", "accuracy"])
def test_nothing_is_added_to_a_column_of_two_metrics(name, metric):
    (r,), _ = fetch({"openai/gpt-7": [entry(name, 12.5, metric=metric)]})
    assert r.held == f"which metric of {name}?"


COPIES = ["DeepSWE", "MCP Atlas", "GPQA Diamond", "BrowseComp", "SciCode"]


def test_copies_are_held():
    same = [entry(b, 50 + i) for i, b in enumerate(COPIES)]
    rows, _ = fetch({"openai/gpt-7": same, "openai/gpt-7-preview": same}, resolve=lambda n: n.split("/")[1],
                    baseline={("gpt-7", "deepswe"): 0.5, **{("gpt-7", b): 0.1 for b in ("mcpatlas", "gpqa-diamond", "browsecomp", "scicode")}})
    assert {r.model for r in rows if r.held} == {"openai/gpt-7-preview"}
    other = [*same[:4], entry(COPIES[4], 10)]
    rows, _ = fetch({"openai/gpt-7": same, "openai/gpt-8": other})
    assert not any(r.held for r in rows)


def test_equal_to_artificial_analysis_is_held():
    models = {"openai/gpt-7": [entry("GPQA Diamond", 89), entry("SciCode", 50)]}
    resolve = lambda n: "gpt-7"  # noqa: E731
    aa = {("gpt-7", "aa-gpqa-diamond"): 0.89, ("gpt-7", "aa-sci-code"): 0.52}
    assert [r.benchmark for r in fetch(models, resolve=resolve, baseline=aa)[0] if r.held] == ["gpqa-diamond"]
    assert not any(r.held for r in fetch(models, resolve=resolve, baseline={**aa, ("gpt-7", "gpqa-diamond"): 0.89})[0])


CARD_TEXT = """| GPQA Diamond | 88.0 |
| AutomationBench (AA) | **65.0** |
<tr><td>SciCode</td>
<td>65.5</td></tr>
| AA-LCR | 88 |
| MCP Atlas (AA) | 7.5 |
It solves 33% of DeepSWE. On GDP.pdf of Artificial Analysis it is better.
"""


def test_scores_a_card_cites_from_artificial_analysis():
    models = {"alibaba/qwen5": [entry(b, v, CARD) for b, v in
                                (("GPQA Diamond", 88), ("AutomationBench", 65), ("SciCode", 65.5), ("MCP Atlas", 7.5), ("DeepSWE", 33))]}
    rows, context = fetch(models, Answer(CARD_TEXT.encode()))
    assert {r.benchmark for r in rows} == {"gpqa-diamond", "scicode", "deepswe"} and not any(r.held for r in rows)
    assert context.dropped == {"Artificial Analysis's, by the model card": 2}
    assert context.asked == ["https://huggingface.co/Qwen/Qwen5/raw/main/README.md"]
    # not asked again for what is known
    again, context = fetch(models, Answer(CARD_TEXT.encode()), last_good=rows, resolve=lambda n: "qwen5",
                           baseline={("qwen5", "automationbench"): 0.6, ("qwen5", "mcpatlas"): 0.7})
    assert len(again) == 5 and not context.asked


def test_unreadable_cards():
    models = {f"alibaba/qwen{i}": [entry("DeepSWE", 30 + i, f"https://huggingface.co/Qwen/Qwen{i}")] for i in range(5)}
    rows, context = fetch(models, *[http_error(404) for _ in range(3)])
    assert [r.held for r in rows] == ["its model card could not be read"] * 5 and len(context.asked) == models_dev.GIVE_UP


def test_archive():
    link = tarfile.TarInfo("models.dev-dev/models/openai/link.toml")
    link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
    provider = tarfile.TarInfo("models.dev-dev/providers/x/models/y.toml")
    commit, files = models_dev.models(archive({"openai/gpt-7": []}, extra=[link, provider]))
    assert commit == COMMIT and files.keys() == {"openai/gpt-7"}
    for bad in (b"<html>", archive({"openai/gpt-7": []})[:60], archive({"openai/gpt-7": []}, commit="main"), archive({"a/b": "x = "})):
        with pytest.raises(SourceError):
            models_dev.models(bad)


def test_too_small_an_archive(monkeypatch):
    monkeypatch.setattr(models_dev, "MIN_ENTRIES", 2)
    with pytest.raises(SourceError, match="1 models with 1 scores"):
        fetch({"openai/gpt-7": [entry("DeepSWE", 50)]})


def test_aliases():
    names = {r["model_slug"]: r["model_name"] for r in baseline_rows()}
    identity = Identity(names.items(), baseline.releases(BASELINE))
    assert check_table(identity._source(models_dev.ID), names) == ["no such model: kimi-3-2-flash"]     # on carried boards only
    identity.add("kimi-3-2-flash", "Kimi 3.2 Flash")
    slug = lambda name: identity.resolve(name, models_dev.ID).slug  # noqa: E731
    assert slug("anthropic/claude-fable-5") == "claude-fable" and slug("moonshotai/kimi-k3.2-flash") == "kimi-3-2-flash"
    for denied in ("deepseek/deepseek-v4-pro", "alibaba/qwen3.8-max-0902", "mistral/magistral-medium-latest"):
        assert slug(denied) is None
