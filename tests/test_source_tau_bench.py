"""The adapter of τ-bench's banking domain (benchgap.sources.tau_bench), on small made-up files."""
import pytest

from benchgap.sources import tau_bench
from benchgap.sources.rows import SourceError, best
from test_source_owners import run


def submission(model="GPT-7", score=46.90721649484536, effort="xhigh", retrieval="alltools", version="1.0.1", user="gpt-5.2",
               kind="standard", by="Sierra", checked=None, **more):
    return {
        "model_name": model, "model_organization": "OpenAI", "submitting_organization": by, "submission_date": "2026-08-04",
        "submission_type": kind, "reasoning_effort": effort, "contact_info": {"name": "Jane Roe", "email": "jane@example.com"},
        "results": {"airline": None, "banking_knowledge": {"pass_1": score, "pass_4": 27.8, "cost": None, "retrieval_config": retrieval}},
        "methodology": {"evaluation_date": "2026-07-22", "tau2_bench_version": version, "user_simulator": user,
                        "verification": {"modified_prompts": False, "omitted_questions": False, **(checked or {})}},
        "model_release": {"release_date": "2026-07-09"}, **more,
    }


def fetch(*files, **lists):
    names = [f"run-{i}_sierra_2026-08-04" for i in range(len(files))]
    return run(tau_bench, {"submissions": names, "voice_submissions": ["voice"], "legacy_submissions": ["old"], **lists}, *files)


def test_scores():
    rows, context, asked = fetch(
        submission(), submission(effort="high", score=50), submission("Plain", 9.79, None, model_release=None),
        submission("Opus", 30, "enabled", by="Somebody"))
    assert [url.split("/submissions/")[1] for url in asked] == ["manifest.json"] + [
        f"run-{i}_sierra_2026-08-04/submission.json" for i in range(4)]     # no voice agents, no τ-bench 1
    gpt, opus, plain = best(rows)
    assert (gpt.model, gpt.score, gpt.setting) == ("GPT-7", 0.469072, "xhigh, AllTools retrieval")    # the highest effort, not score
    assert (gpt.run_date, gpt.release, gpt.publisher, gpt.tier) == ("2026-07-22", "2026-07-09", "OpenAI", "")
    assert gpt.source_url == ("https://github.com/sierra-research/tau2-bench/tree/main/web/leaderboard/public/submissions/"
                              "run-0_sierra_2026-08-04")
    assert (plain.score, plain.setting, plain.release) == (0.0979, "effort not stated, AllTools retrieval", "")
    assert opus.tier == "vendor-reported" and opus.rank == plain.rank < gpt.rank
    assert context.upstream == "v1" and not context.dropped and not context.reviews
    assert "Jane" not in repr((rows, context)) and "jane@" not in repr((rows, context))


def test_left_out():
    none = submission(results={"airline": {"pass_1": 80}})
    rows, context, _ = fetch(
        submission(), none, submission(score=None), submission(kind="custom"), submission(retrieval="terminal"), submission(effort="none"),
        submission(user="gpt-7"), submission(checked={"modified_prompts": True}), submission(checked={"omitted_questions": True}),
        submission(version="0.2.1-dev"), submission(version="1.1.0"), submission(methodology=None))
    assert len(rows) == 1
    assert context.dropped == {
        "without the banking domain": 2, "a system of its own, not the benchmark's agent": 1, "with other search tools": 1,
        "without reasoning": 1, "with another user, other prompts or not all tasks": 3, "graded by another version": 3}
    assert context.reviews.keys() == {"τ-bench 1.1.0", "τ-bench None"}      # a known older one needs no person


@pytest.mark.parametrize("body, why", [
    (submission(score=101), "101 is not a percentage"),
    (submission(score="46.9"), "'46.9' is not a percentage"),
    (submission(score=True), "True is not a percentage"),
    (submission(score=0.469), "fractions"),
    ({k: v for k, v in submission().items() if k != "model_name"}, "run-0_sierra_2026-08-04: KeyError: 'model_name'"),
    (submission(results=None), "AttributeError"),
    ([1], "TypeError"),
    (b"<html>", "JSONDecodeError"),
])
def test_failures(body, why):
    with pytest.raises(SourceError, match=why):
        fetch(body)


@pytest.mark.parametrize("names, why", [
    (["../../secret"], "not a list of folders"), ([7], "not a list of folders"), ("run", "not a list of folders"),
    ([f"run-{i}" for i in range(201)], "201 submissions"),
])
def test_bad_manifest(names, why):
    with pytest.raises(SourceError, match=why):
        fetch(submission(), submissions=names)
    with pytest.raises(SourceError, match="manifest.json: KeyError"):
        run(tau_bench, {"voice_submissions": []})
