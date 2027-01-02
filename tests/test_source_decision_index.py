"""The adapter of the Decision Index (benchgap.sources.decision_index), on a small made-up file."""
import json
from importlib import resources

import pytest

from benchgap.sources import checks, decision_index as di
from benchgap.sources.rows import Context, SourceError
from test_sources import DAY, Answer, client

CARD = "---\npretty_name: Decision Index\nlicense: cc-by-4.0\n---\n"
SUITE = {"headline": "balanced_skill", **dict(zip(("label", "edition", "corpus_sha256"), di.EDITION))}
SITE = {"clef": "cloudflare-clef", "lev": "lev", "gpt-6-luna": "gpt-6-luna", "jev-1.16": "jev-1-16"}
FROZEN = {(slug, b): 0.5 for slug in ("cloudflare-clef", "lev") for b in di.CONTINUES}


def system(engine, full=50.0, area=0.5, pending=0, kind="LoRA", **more):
    return {"engine": engine, "name": f"The {engine}", "meta": {"kind": kind}, "pending": pending, "v03": {"v": full, "pub": 99},
            "categories": [{"id": a, "combined": area, "raw": 0.9, "skill": 0.9} for a in di.AREAS], **more}


def index(*systems, **suite):
    jev = system("jev", 66.25, 0.6, version="jev-1.16.0", kind=None,
                 references=[{"model": "GPT-6 Astra (max)", "score": 0.9}])
    return {"generated_utc": "2026-12-31T02:12:48Z", "suite": {**SUITE, **suite}, "models": list(systems), "jev": jev}


def fetch(doc, card=CARD, **context):
    c, _, _ = client(Answer(card.encode()), Answer(doc if isinstance(doc, bytes) else json.dumps(doc).encode()))
    context = Context(**{"today": DAY, "resolve": SITE.get, "baseline": FROZEN, **context})
    return di.fetch(c, context), context


GOOD = (system("clef"), system("lev", 50.04, pending=0.24))


def test_scores():
    rows, context = fetch(index(*GOOD, system("new-4b"), system("half-done", pending=0.05)))
    checks.valid(rows, di.CONTINUES)
    assert len(rows) == 3 * 6 and {r.benchmark for r in rows} == di.CONTINUES
    score = {(r.model, r.benchmark): r.score for r in rows}
    assert score["lev", "decisionindex"] == 0.5004          # a percentage; its pending runs do not keep out a system of the site
    assert score["jev-1.16", "decisionindex"] == 0.6625   # by version, not as 'jev'
    assert score["jev-1.16", "jevdecisionindex03retrieval"] == 0.6    # a fraction already
    assert {r.source_url for r in rows} == {di.PAGE}
    assert [(k.model, k.name) for k in context.models] == [("new-4b", "The new-4b")]
    assert sum(context.dropped.values()) == 2 and not context.closed and not context.boards and not context.reviews
    assert context.upstream == "Decision Index 0.4.1, 2026-12-31"


def test_a_system_added_later_is_offered_as_a_new_model():
    first, was = fetch(index(*GOOD, system("old-4b")))
    later = index(*GOOD, system("old-4b"), system("jev-1.17", version="jev-1.17.0", kind=None), system("mode", kind="inference technique"),
                  system("half-done", pending=0.05))
    later["models"][3]["meta"]["org"] = {"id": "typesafe-ai", "name": "typesafe.ai"}
    rows, context = fetch(later, last_good=first, last_models=was.models)
    new = [r for r in rows if r.model not in SITE]
    assert {r.benchmark for r in new} == di.CONTINUES and {(r.model, r.publisher) for r in new} == {("jev-1.17", "typesafe.ai")}
    assert {m.model for m in context.models} == {"old-4b", "mode"}
    assert not any(r.publisher for r in rows if r.model in SITE)       # a maker is not held against a match by name


def test_a_general_model_in_a_decision_mode_is_not_that_model():
    rows, context = fetch(index(*GOOD, system("gpt-6-luna", kind="hosted API")))
    assert "gpt-6-luna" not in {r.model for r in rows} and "gpt-6-luna" in context.reviews


def test_systems_that_left_are_reported():
    _, context = fetch(index(system("clef")))
    assert [*context.reviews.values()] == ["withdrawn or renamed: lev"]


def test_a_new_edition_is_a_new_benchmark():
    changed = (system("clef", 58.0), system("lev", 41.0))
    rows, context = fetch(index(*changed, label="Decision Index 0.5", edition="release-v5", corpus_sha256="x"))
    assert {r.benchmark for r in rows} == {"decision-index-0-5"} == context.boards.keys()
    assert context.closed.keys() == di.CONTINUES
    checks.valid(rows, context.boards.keys())
    # and the one after that closes it
    _, later = fetch(index(*changed, label="Decision Index 0.6", edition="release-v6", corpus_sha256="y"), last_good=rows)
    assert later.closed["decision-index-0-5"] == "superseded by Decision Index 0.6"


@pytest.mark.parametrize("change", [
    {"corpus_sha256": "other tests"}, {"edition": "release-v5"}, {"label": "Vision Index 1", "edition": "x"},
    {"headline": "balanced_raw"},
])
def test_an_unclear_edition_is_refused(change):
    with pytest.raises(SourceError):
        fetch(index(*GOOD, **change))


@pytest.mark.parametrize("doc, why", [
    (b"<html>", "not as expected"),
    ({"suite": SUITE}, "not as expected"),
    (index(system("clef", 120.0)), "120.0 is not a percentage"),
    (index(system("clef", area=45.0)), "arts is 45"),
    (index(system("clef", None)), "None is not a percentage"),
    (index(system("clef", 58.0), system("lev")), "another edition"),       # the same label, other scores
    (index({**system("clef"), "categories": []}), "not as expected"),
])
def test_bad_files_are_refused(doc, why):
    with pytest.raises(SourceError, match=why):
        fetch(doc)


def test_full_scores_in_another_unit_are_refused():
    doc = index(system("clef", 0.5))
    doc["jev"]["v03"]["v"] = 0.66
    with pytest.raises(SourceError, match="not percentages"):
        fetch(doc, baseline={})


def test_the_licence_is_checked():
    with pytest.raises(SourceError, match="CC BY"):
        fetch(index(*GOOD), card=CARD.replace("cc-by-4.0", "cc-by-nc-4.0"))


def test_names():
    path = resources.files("benchgap.sources") / "aliases" / "decision-index.json"
    table = json.loads(path.read_text(encoding="utf-8"))["accept"]
    assert table["drex-max-v1"] == "drex-max"
    assert len(set(table.values())) == len(table)      # no two systems of the index are one of the site's
