"""The model makers' own results on Hugging Face: offline, on small made-up answers."""
import json

import pytest

from benchgap.sources import checks
from benchgap.sources import huggingface_makers as hf
from benchgap.sources.http import Response
from benchgap.sources.rows import Context, SourceError, best
from test_sources import DAY, Answer, client, http_error

AIME, HMMT, MMMU = (("MathArena/aime_2026",) * 2, ("MathArena/hmmt_feb_2026",) * 2, ("MMMU/MMMU_Pro", "mmmu_pro_vision"))


@pytest.fixture(autouse=True)
def waits(monkeypatch):
    """Two makers only, and no real waiting."""
    monkeypatch.setattr(hf, "MAKERS", {"zai-org": "ZhipuAI", "thinkingmachines": "Thinking Machines"})
    waited = []
    monkeypatch.setattr(hf.time, "sleep", waited.append)
    return waited


def record(task=AIME, value=95.3, url="https://huggingface.co/zai-org/GLM-9", notes=None, **more):
    data = {"dataset": {"id": task[0], "task_id": task[1]}, "value": value, "date": "2026-12-20T10:00:00.000Z"}
    if url is not None:
        data["source"] = {"url": url, "name": "Model card"}
    if notes:
        data["notes"] = notes
    return {"filename": ".eval_results/a b.yaml", "verified": False, "data": data, **more}


def model(*records, name="zai-org/GLM-9", licence="mit"):
    return {"id": name, "tags": ["text-generation", f"license:{licence}"] if licence else [], "evalResults": list(records)}


def answer(*models, **headers):
    return Answer(json.dumps(models).encode(), {k.replace("_", "-"): v for k, v in headers.items()})


def fetch(*models):
    context = Context(today=DAY)
    c, _, _ = client(answer(*models), answer())
    return hf.fetch(c, context), context


def test_rows():
    rows, context = fetch(model(record(), record(HMMT, 82, url=None), record(MMMU, 76.9, notes="high reasoning, mini-swe-agent v2.4.6")))
    assert [(r.model, r.benchmark, r.score) for r in rows] == [
        ("zai-org/GLM-9", "aime2026", pytest.approx(0.953)), ("zai-org/GLM-9", "hmmtfeb2026", 0.82),
        ("zai-org/GLM-9", "mmmu-pro", pytest.approx(0.769))]
    assert rows[0].source_url == "https://huggingface.co/zai-org/GLM-9/blob/main/.eval_results/a%20b.yaml"
    assert (rows[0].run_date, rows[0].publisher, rows[0].tier) == ("2026-12-20", "ZhipuAI", "")
    assert [(m.model, m.publisher) for m in context.models] == [("zai-org/GLM-9", "ZhipuAI")]
    assert not context.dropped and not context.reviews
    checks.valid(best(rows), set(hf.TASKS.values()))


def test_only_what_the_maker_published():
    other = "cites someone else's page: not the maker's own score"
    for r, why in (
        (record(url="https://matharena.ai/"), other), (record(url="https://huggingface.co/evil/GLM-9"), other),
        (record(url="https://huggingface.co.evil.org/zai-org/GLM-9"), other), (record(url="https://thinkingmachines.ai/x"), other),
        (record(url="https://artificialanalysis.ai/evaluations/aime"), "from Artificial Analysis"),
        (record(notes="Artificial Analysis methodology."), "from Artificial Analysis"), (record(notes="AIME (AA)"), "from Artificial Analysis"),
    ):
        rows, context = fetch(model(r))
        assert not rows and context.dropped == {why: 1}, r
    # an open pull request, a record that could not be read, and a task that is not one of ours
    rows, context = fetch(model(record(pullRequest=3), {"filename": "x.yaml", "error": "bad"}, record(("cais/hle", "hle"))))
    assert not rows and not context.dropped
    own_site = record(url="https://thinkingmachines.ai/model-card/")
    assert not fetch(model(own_site))[0]
    c, _, _ = client(answer(), answer(model(own_site, name="thinkingmachines/Inkling-9")))
    assert len(hf.fetch(c, Context(today=DAY))) == 1


def test_only_open_licences():
    for licence in ("other", "cc-by-nc-4.0", "llama3.1", None):
        rows, context = fetch(model(record(), licence=licence))
        assert not rows and context.dropped == {"the repository has no open licence": 1}
        assert context.models       # that the model exists is known all the same
    for licence in ("apache-2.0", "mit", "cc-by-4.0"):
        assert len(fetch(model(record(), licence=licence))[0]) == 1


def test_other_measurements_are_left_out():
    for notes in ("With Python tool.", "With tools", "Text-only subset.", "MMMU-Pro v2", "Agentic", "best of 4", "pass@5", "the hard split"):
        rows, context = fetch(model(record(notes=notes)))
        assert not rows and context.dropped == {"another measurement, by its notes": 1}, notes
    for notes in ("no-tools", "Mean@64", "Pass@1", "mini-swe-agent v2.4.6.", "Bash-only scaffold.", "Thinking Mode"):
        assert len(fetch(model(record(notes=notes)))[0]) == 1, notes


def test_values_that_are_not_clearly_percentages():
    for value in (0.953, 1, 0, -3, 101, 1208190, "95.3", None, True, float("nan")):
        rows, context = fetch(model(record(value=value), record(HMMT, 80)))
        assert [r.benchmark for r in rows] == ["hmmtfeb2026"], value
        assert list(context.reviews) == ["zai-org/GLM-9 on aime2026"]


def test_two_results_for_one_benchmark():
    rows, _ = fetch(model(record(value=99, notes="xhigh"), record(value=90)))
    assert best(rows)[0].score == 0.9 and not best(rows)[0].held    # the plain one, not the better
    rows, _ = fetch(model(record(value=99, notes="xhigh"), record(value=90, notes="Claude Code")))
    assert all(r.held for r in rows)
    rows, _ = fetch(model(record(value=90.4), record(value=90)))
    assert not any(r.held for r in rows)


def test_pages_and_the_bound_on_requests(monkeypatch):
    following = '<https://huggingface.co/api/models?cursor=x>; rel="next"'
    c, asked, _ = client(answer(model(record()), link=following), answer(model(record(), name="zai-org/GLM-8")), answer())
    assert {r.model for r in hf.fetch(c, Context(today=DAY))} == {"zai-org/GLM-9", "zai-org/GLM-8"} and len(asked) == 3
    assert "author=zai-org&" in asked[0].full_url and asked[1].full_url.endswith("cursor=x")
    monkeypatch.setattr(hf, "MAX_REQUESTS", 5)
    c, asked, _ = client(*[answer(link=following) for _ in range(9)])
    with pytest.raises(SourceError, match="more than 5 requests"):
        hf.fetch(c, Context(today=DAY))
    assert len(asked) == 5
    c, _, _ = client(answer(link='<https://elsewhere.example/>; rel="next"'))
    with pytest.raises(SourceError, match="next page"):
        hf.fetch(c, Context(today=DAY))


def test_waits_for_the_rate_limit(waits):
    hf.pause(Response("", b"", {"ratelimit": '"api";r=4;t=133'}))
    hf.pause(Response("", b"", {"ratelimit": '"api";r=480;t=133'}))
    hf.pause(Response("", b"", {}))
    assert waits == [134]
    c, _, _ = client(*[http_error(429)] * 4, answer(model(record())), answer())
    assert len(hf.fetch(c, Context(today=DAY))) == 1 and waits == [134, 300]
    c, asked, _ = client(*[http_error(429)] * 8)
    with pytest.raises(SourceError, match="429"):       # waits once, not for every maker
        hf.fetch(c, Context(today=DAY))
    assert len(asked) == 8


def test_unreadable_answers_fail_the_source():
    for body in (b"<html>", b'{"error": "x"}', b'["x"]', json.dumps([model(record(), name="evil/GLM-9")]).encode()):
        c, _, _ = client(Answer(body))
        with pytest.raises(SourceError):
            hf.fetch(c, Context(today=DAY))
    c, _, _ = client(answer(model(record())), http_error(404))      # all makers or none
    with pytest.raises(SourceError, match="404"):
        hf.fetch(c, Context(today=DAY))
