"""MathArena: offline, on small made-up files."""
import pytest

from benchgap.sources import matharena
from benchgap.sources.rows import SourceError, best
from test_source_owners import run

SETS = {key: f"MathArena/set{i}_outputs" for i, key in enumerate(matharena.COMPETITIONS)}
AIME = "aime--aime_2026"


def card(key, problems, outputs, badge=""):
    link = f'<a href="https://huggingface.co/datasets/{outputs}" target="_blank">Outputs</a>' if outputs else ""
    return (f'<div class="competition-card competition-card--x"><h3 class="card__title">T</h3>{badge}<p> {problems} problems, 2 models </p>'
            f'<a href="/?comp={key}">View scores</a>{link}</div>\n')


def page(*extra, leave=(), **problems):
    return "".join([*(card(k, problems.get(b.replace("-", "_"), n), SETS[k]) for k, (b, n, _) in matharena.COMPETITIONS.items()
                      if k not in leave), *extra]).encode()


def hub(**other):
    return [{"id": d, "tags": ["license:" + other.get(k.split("--")[0], "cc-by-sa-4.0")]} for k, d in SETS.items()]


def line(name="GPT-7 (max)", score="91.67", maker="OpenAI", predicted="no", cell="", mark="<span>"):
    return (f'<tr class="model-row"\n data-config="x/y">\n<td class="model-name"><a class="model-link" href="/models/x">\n {name}\n<span>!</span></a></td>'
            f'<td class="left-row">{maker}</td><td class="right-row metric-bar-cell metric-bar-cell--accuracy" style="--bar-width: 1%;"\n{cell}'
            f'data-predicted="{predicted}">\n<span class="metric-bar-value">\n{mark}{score}%</span><span class="small-ci">± 1.00%</span></span></td></tr>')


def table(*lines, head="Accuracy (± 95% CI)"):
    return {"problem_table": "", "table": f"<table><th>{head}</th>{''.join(lines or [line()])}</table>"}


def tables(first=None, n=len(SETS)):
    return [first or table(), *[table()] * (n - 1)]


def test_matharena():
    refused = """data-refusal-stats='{"accuracy": "51.06%", "refused": "48.94%", "total": 47}' """
    rows, context, asked = run(matharena, page(), hub(aime="cc-by-nc-sa-4.0"), *tables(table(
        line(), line("GPT-7 (low)", "95.00"), line("GLM 7", "96.667", "Z.ai"), line("Tom &amp; Co (Think)", "0.00", "Tom"),
        line("Claude-Opus-7 (max)", "51.06", "Anthropic", cell=refused, mark='<span class="refusal-mark">'),
        line("Grok 7 (low)", "40.00", "xAI"), line("Qwen7-4B", "89.68", predicted="yes"), line("GLM 7 (max, OpenCode)", "40.00"))))
    got = {r.model: r for r in best(rows) if r.benchmark == "aime2026"}
    gpt = got["GPT-7"]      # the highest effort, not the highest score
    assert (gpt.score, gpt.setting, gpt.publisher, gpt.held) == (0.9167, "max", "OpenAI", "")
    assert gpt.source_url == "https://matharena.ai/?comp=aime--aime_2026"
    assert got["GLM 7"].score == 0.96667 and got["Tom & Co"].score == 0
    assert got["Claude-Opus-7"].score == 0.5106 and "48.94%" in got["Claude-Opus-7"].held
    assert "low effort" in got["Grok 7"].held
    assert got.keys() == {"GPT-7", "Grok 7", "GLM 7", "Tom & Co", "Claude-Opus-7"}
    assert context.dropped == {"partly estimated: not run on all problems": 1, "in another harness": 1}
    assert {r.benchmark for r in rows} == matharena.CONTINUES | matharena.BOARDS.keys() and not context.failed
    assert len(asked) == 2 + len(SETS) and asked[2] == "https://matharena.ai/competition_tables/aime--aime_2026"


def test_matharena_keeps_the_effort_of_a_name_it_knows():
    rows, _, _ = run(matharena, page(), hub(), *tables(), resolve={"GPT-7 (max)": "gpt-7-thinking"}.get)
    assert {r.model for r in rows} == {"GPT-7 (max)"}


def test_matharena_competitions_come_and_go():
    rows, context, _ = run(
        matharena, page(card("arxiv--november", 49, "MathArena/n_outputs"), card("arxiv--december", 49, ""),
                        card("imo--imo_2025", 6, "MathArena/i_outputs", "<span>Deprecated</span>"),
                        card("overall--smallmath", 600, "MathArena/s_outputs"), leave=[AIME]),
        hub(), *tables(n=len(SETS) - 1))
    assert context.reviews.keys() == {"MathArena's competition arxiv--november"}
    assert context.closed.keys() == {"aime2026"} and "aime2026" not in {r.benchmark for r in rows}


@pytest.mark.parametrize("site, licences, first, why", [
    (page(aime2026=29), hub(), None, "30 problems"),
    (page(), hub(aime="proprietary"), None, "licence license:proprietary"),
    (page(), [d for d in hub() if d["id"] != SETS[AIME]], None, "not stated"),
    (page(), hub(), table(head="Points"), "no accuracy"),
    (page(), hub(), table(line(score="0.92")), "fractions now"),
    (page(), hub(), table(line(score="n/a")), "no score"),
    (page(), hub(), table(line(), line().replace("model-row", "row")), "cannot be read"),
    (page(), hub(), {"problem_table": ""}, "table"),
])
def test_matharena_board_failures(site, licences, first, why):
    """The board keeps its last good rows, the others go on."""
    asked = first is not None
    rows, context, _ = run(matharena, site, licences, *(tables(first) if asked else tables(n=len(SETS) - 1)))
    assert context.failed.keys() == {"aime2026"} and why in context.failed["aime2026"]
    assert {r.benchmark for r in rows} == matharena.BOARDS.keys()


def test_matharena_another_page():
    with pytest.raises(SourceError, match="no competitions"):
        run(matharena, b"<html></html>")
