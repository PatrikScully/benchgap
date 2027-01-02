"""The adapter of JevBench (benchgap.sources.jevbench), on a small made-up feed."""
import json
from importlib import resources

import pytest

from benchgap.sources import checks, jevbench as jb
from benchgap.sources.rows import Context, SourceError
from test_sources import DAY, Answer, client

SITE = {"jev-1.16.0": "jev-1-16", "clef": "cloudflare-clef", "nev-2b": "nev-2b"}


def system(key, intelligence=80.0, calibration=90.0, score=None, listing="ranked", method="v1.7", name=None, day=None):
    return {"key": key, "name": name or key, "listing": listing, "method": method, "draw": day and {"measured_on": day},
            "axes": {"intelligence": intelligence, "calibration": calibration, "speed": 99.0, "cost": 1.0},
            "capability": {"score": (intelligence + calibration) / 2 if score is None else score}, "composite_score": 12.0}


def feed(*systems, method="v1.7", **more):
    return {"schema_version": 2, "benchmark": "JevBench", "revision": "v1.8.9", "headline": "capability",
            "method": {"label": method}, "systems": list(systems), **more}


def fetch(doc):
    c, _, _ = client(Answer(doc if isinstance(doc, bytes) else json.dumps(doc).encode()))
    context = Context(today=DAY, resolve=SITE.get)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(jb, "MIN_SYSTEMS", 1)
        return jb.fetch(c, context), context


def test_scores():
    rows, context = fetch(feed(
        system("jev-1.16.0", 79.38, 99.35, method=None, name="Jev 1.16.0 (TypeSafe AI)", day="2026-12-17"),
        system("clef", 52.88, 90.33, 71.6),                     # rounded by the source
        system("nev-2b", method="v1.6"), system("clef", listing="wrapper"),
        system("new-4b", name="New 4B (somebody, a fine-tune)")))
    checks.valid(rows, jb.BOARDS.keys())
    assert [(r.model, r.score, r.run_date) for r in rows] == [("jev-1.16.0", 0.89365, "2026-12-17"), ("clef", 0.716, "")]
    assert [(m.model, m.name) for m in context.models] == [("new-4b", "New 4B")]
    assert sum(context.dropped.values()) == 3 and context.upstream == "v1.8.9"


def test_a_system_without_scores_is_not_read():
    missing = {**system("clef", listing="unranked"), "axes": {}, "capability": {"score": None}}
    assert len(fetch(feed(system("jev-1.16.0"), missing))[0]) == 1


@pytest.mark.parametrize("doc, why", [
    (b"<html>", "not as expected"),
    (feed(system("clef"), method="v1.8"), "another measurement"),
    (feed(system("clef"), schema_version=3), "another layout"),
    (feed(system("clef"), headline="composite"), "its headline score"),
    (feed(system("clef", score=12.0)), "not the mean"),
    (feed(system("clef", 180.0, 90.0)), "135.0 is not a percentage"),
    (feed(system("clef", 0.8, 0.9)), "fractions now"),
    (feed({**system("clef"), "capability": {}}), "not as expected"),
    (feed(), "only 0 systems"),
])
def test_bad_feeds_are_refused(doc, why):
    with pytest.raises(SourceError, match=why):
        fetch(doc)


def test_names():
    path = resources.files("benchgap.sources") / "aliases" / "jevbench.json"
    table = json.loads(path.read_text(encoding="utf-8"))
    accept = table["accept"]
    assert accept["qwen3.8-27b"] == "qwen3-8-27b-chutes"        # one host's run, not Qwen3.8-27B itself
    assert len(set(accept.values())) == len(accept) and not accept.keys() & table["deny"].keys()
