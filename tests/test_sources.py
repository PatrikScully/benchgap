"""The sources of measured scores (benchgap.sources): offline, on small made-up files."""
import csv
import functools
import email.message
import gzip
import hashlib
import io
import json
import re
import urllib.error
import zipfile
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchgap import cli
from benchgap.db import connect, init_db
from benchgap.ingest import ingest_csv
from benchgap.sources import adapters, baseline, checks, epoch, merge, publish, registry, report, run
from benchgap.sources.boards import capability
from benchgap.sources.http import Client, Response, retry_after
from benchgap.sources.identity import Identity, check_table, display_name, key, loose, split_effort
from benchgap.sources.rows import (
    AA_MARK, CAPABILITIES, MAX_TEXT, TIERS, Board, Context, Known, Row, SourceError, best, blocked, order, real_date, tidied, tidy)
from benchgap.sources.store import Store, to_csv

DAY, NEXT = "2027-01-02", "2027-01-03"
PAGE = "https://example.org/board"


def row(model, benchmark="board", score=0.5, **more):
    return Row(model, benchmark, score, more.pop("source_url", PAGE), **more)


# --- the registry ---------------------------------------------------------------


def test_registry():
    entries = registry()
    assert {"benchlm", "epoch", "vals", "models-dev", "decision-index", "parsebench", "huggingface-makers", "terminal-bench",
            "bug-hunt-bench", "skillsbench", "openrouter", "nyt-connections", "deepswe", "extractbench", "flutter-bench",
            "researchclawbench", "autorlbench", "livebench", "jevbench", "mmmu", "jobbench", "programbench", "secbenchpro", "tau-bench", "matharena"} == set(entries)
    for sid, s in entries.items():
        assert s["tier"] in TIERS and (s["tier"] == "archived") == bool(s["frozen"]), sid
        assert all(s[f] for f in ("name", "url", "license", "license_url", "attribution", "changes")), sid
        assert s["url"].startswith("https://") and s["license_url"].startswith("https://")
        assert not s["attribution"].endswith("."), "the pages put the full stop"
    assert list(entries)[-1] == "models-dev"        # the last resort
    frozen = {r["benchmark"] for r in baseline_rows()}
    for sid, a in adapters().items():
        assert a.ID == sid and a.MIN_ROWS > 0
        assert a.CONTINUES <= frozen and not a.BOARDS.keys() & frozen, sid
        assert all(b.capability in CAPABILITIES and b.label and b.description for b in a.BOARDS.values()), sid
        assert {b.harness for b in a.BOARDS.values()} <= {"epoch-ai", "vals-ai", "published"}, sid


def test_the_documents_list_every_source():
    """The README's table has the sources in the registry's order, which decides whose score is shown."""
    root = Path(__file__).resolve().parents[1]
    readme, notices = ((root / name).read_text(encoding="utf-8") for name in ("README.md", "THIRD_PARTY_NOTICES.md"))
    tier, listed = "", []
    for line in readme[readme.index("| Tier | Source |"):].split("\n\n")[0].split("\n")[2:]:
        first, source = (c.strip() for c in line.split("|")[1:3])
        tier = first or tier
        listed.append((tier, re.search(r"\]\((.+?)\)", source)[1]))
    entries = sorted(registry().values(), key=lambda s: TIERS.index(s["tier"]))     # (stable: as in the file)
    assert listed == [(s["tier"], s["url"]) for s in entries]
    assert all(s["url"] in notices for s in entries)


# --- the HTTP client ------------------------------------------------------------


class Answer(io.BytesIO):
    def __init__(self, body=b"", headers=None, url=PAGE):
        super().__init__(body)
        self.headers = headers or {}
        self.geturl = lambda: url


def client(*answers, **options):
    """A client whose requests get these answers in turn; an exception is raised. Returns it, its requests and its pauses."""
    left, asked, pauses, now = list(answers), [], [], [0.0]

    def open_(req, timeout):
        asked.append(req)
        answer = left.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer

    def sleep(s):
        pauses.append(s)
        now[0] += s

    return Client(open_, sleep, lambda: now[0], **options), asked, pauses


def http_error(code, **headers):
    message = email.message.Message()
    for k, v in headers.items():
        message[k.replace("_", "-")] = v
    return urllib.error.HTTPError(PAGE, code, "", message, None)


def test_client_retries_when_it_helps():
    c, asked, pauses = client(http_error(429, Retry_After="30"), TimeoutError("slow"), Answer(b"{}"))
    assert c.get(PAGE).json() == {}
    assert pauses[0] == 30 and len(asked) == 3
    c, _, pauses = client(http_error(429, ratelimit='"api";r=0;t=133'), Answer())      # Hugging Face's way to say it
    c.get(PAGE)
    assert pauses[0] == 133
    assert "benchgap" not in asked[0].get_header("User-agent")

    c, asked, _ = client(http_error(404))
    with pytest.raises(SourceError, match="HTTP 404"):
        c.get(PAGE)
    c, asked, pauses = client(http_error(503, Retry_After="86400"))
    with pytest.raises(SourceError, match="asked to wait"):
        c.get(PAGE)
    assert pauses == []
    c, asked, _ = client(*[ConnectionResetError()] * 4)
    with pytest.raises(SourceError, match="4 tries"):
        c.get(PAGE)


def test_client_is_polite_and_bounded():
    c, _, pauses = client(Answer(), Answer(), Answer())
    c.get(PAGE), c.get(PAGE), c.get("https://other.example/")
    assert pauses == [1.0]      # only between two requests to one host
    c, _, _ = client(Answer(b"x" * 100))
    with pytest.raises(SourceError, match="larger than 10"):
        c.get(PAGE, max_bytes=10)
    c, _, _ = client(*[Answer(b"half", {"Content-Length": "8"}) for _ in range(4)])
    with pytest.raises(SourceError, match="IncompleteRead"):
        c.get(PAGE)
    c, asked, _ = client()
    for url in ("http://example.org/", "https://benchlm.ai/data", "https://www.artificialanalysis.ai/x"):
        with pytest.raises(SourceError):
            c.get(url)
    assert not asked


def test_a_source_has_a_limited_time():
    """A site that hangs on every page, or asks to wait on each, costs its own time only."""
    c, asked, pauses = client(*[TimeoutError("slow")] * 50)
    c.limit(100)
    for _ in range(50):
        with pytest.raises(SourceError):
            c.get(PAGE)
    assert sum(pauses) <= 100 and len(asked) < 50
    c, asked, pauses = client(*[http_error(503, Retry_After="120")] * 50)
    c.limit(600)
    for _ in range(9):
        with pytest.raises(SourceError):
            c.get(PAGE)
    assert sum(pauses) <= 600
    c, asked, _ = client(Answer(b"{}"))
    c.limit(0)
    with pytest.raises(SourceError, match="no time left"):
        c.get(PAGE)
    assert not asked
    c.limit(10)     # the next source has its own
    assert c.get(PAGE).json() == {}
    assert len(adapters()) * 60 < run.ALL_TIME <= 45 * 60 - 300 and run.SOURCE_TIME <= run.ALL_TIME / 4


def test_retry_after():
    assert retry_after("12") == 12 and retry_after("") is None and retry_after("soon") is None
    assert retry_after("Wed, 21 Oct 2015 07:28:00 GMT") == 0


# --- rows and checks ------------------------------------------------------------


def test_best_row():
    rows = [row("m", score=0.9, rank=1), row("m", score=0.4, rank=6), row("m", score=0.5, rank=6, run_date="2026-01-01"),
            row("m", score=0.99, rank=7, held="odd")]
    assert best(rows) == [rows[2]]      # the highest effort, then the better run; a held one only without another
    assert best(rows[3:]) == [rows[3]]


def test_artificial_analysis_is_recognised():
    for text in ("GDPval-AA", "AA-Briefcase", "GDP.pdf - AA", "AA", "Artificial Analysis", "artificialanalysis.ai", "artificial-analysis"):
        assert AA_MARK.search(text), text
    assert not any(map(AA_MARK.search, ("DeepSWE", "AAAI", "Isaac", "a11y")))
    assert blocked("https://www.benchlm.ai/x") and blocked("https://artificialanalysis.ai") and not blocked("https://notbenchlm.ai")


@pytest.mark.parametrize("bad", [
    row("m", score=57), row("m", score=float("nan")), row("m", score=-0.1), row("", score=0.5), row("m", "unheard-of"),
    row("m", "critpt"), row("m", "aa-board"), row("m", source_url=""), row("m", source_url="https://benchlm.ai/x"),
    row("m", setting="AA"), row("m", name="Artificial Analysis m"), row("m", tier="good"),
])
def test_invalid_rows_are_refused(bad):
    with pytest.raises(SourceError):
        checks.valid([bad], {"board", "critpt", "aa-board"})


def test_valid_rows_pass():
    checks.valid([row("m", score=0), row("n", score=1, tier="vendor-reported")], {"board"})


def many(n, benchmark="board", score=0.5):
    return [row(f"m{i}", benchmark, score + i / 1000) for i in range(n)]


def test_board_checks():
    last = many(20) + many(4, "small")
    hundredths = [row(r.model, score=r.score / 100) for r in many(20)]
    assert checks.boards(last, last, {}) == ({}, [])
    failed, _ = checks.boards(many(15) + many(4, "small"), last, {})
    assert list(failed) == ["board"] and "15 rows, 20" in failed["board"]
    failed, warnings = checks.boards(many(20), last, {})            # a small board may go, with a warning
    assert not failed and warnings == ["small: 0 rows, 4 the last time"]
    failed, _ = checks.boards(hundredths + last[20:], last, {})
    assert "another unit" in failed["board"]
    failed, _ = checks.boards(hundredths, [], {"board": [0.5] * 20})   # on its first day too
    assert "another unit" in failed["board"]
    failed, _ = checks.boards(many(20, score=0.7) + last[20:], last, {})
    assert "20 of 20 scores moved" in failed["board"]
    one = [row("m0", score=0.95), *last[1:]]
    assert checks.boards(one, last, {}) == ({}, ["m0 on board: 50.0% before, 95.0% now"])


def test_source_checks():
    with pytest.raises(SourceError, match="first run"):
        checks.whole(many(5), [], 10)
    with pytest.raises(SourceError, match="rows, 20 the last time"):
        checks.whole(many(17), many(20), 1)
    checks.whole(many(19), many(20), 1)


def test_a_few_bad_rows_do_not_refuse_a_source():
    good, bad = checks.valid([*many(20), row("x", score=57)], {"board"})
    assert good == many(20) and list(bad) == [("x", "board")] and "57 is not a fraction" in bad["x", "board"]
    with pytest.raises(SourceError, match="2 of 22 rows"):
        checks.valid([*many(20), row("x", score=57), row("y", score=float("nan"))], {"board"})
    assert checks.valid([row("m", score=1 + 1e-9)], {"board"})[0][0].score == 1       # (a rounding, as of 3 / 3 * 100 / 100)


def test_single_scores_hard_to_believe_wait():
    last = many(20)
    leap, unit = [row("m0", score=0.95), *last[1:]], [row("m0", score=0.005), *last[1:]]
    rows, waiting, units = checks.singles(leap, last, {}, DAY)
    assert rows == last and waiting == {"m0 on board": {"since": DAY, "score": 0.95, "why": "a leap"}} and not units
    assert checks.singles(leap, last, waiting, DAY)[0] == last          # a second run on the same day is no second look
    assert checks.singles(leap, last, waiting, NEXT) == (leap, {}, [])
    other = [row("m0", score=0.02 + 0.03), *last[1:]]                    # another value than the one that waits waits again
    assert checks.singles(other, last, waiting, NEXT)[1]["m0 on board"]["since"] == NEXT
    rows, waiting, units = checks.singles(unit, last, {}, DAY)
    assert rows == last and "another unit?" in units[0] and checks.singles(unit, last, waiting, NEXT)[0] == last
    assert checks.singles([row("new", score=0.01), *last], last, {}, DAY)[0][0].score == 0.01


def test_the_numbers_of_the_last_month_are_remembered():
    history = {}
    for day, n in (("2027-01-01", 100), ("2027-01-02", 95)):
        history = checks.remember(history, day, n)
    assert checks.most(history, "2027-01-03") == 100
    assert checks.most(history, "2027-03-01") == 0 and checks.remember(history, "2027-03-01", 86) == {"2027-03-01": 86}


def test_text_from_a_source_is_tidied():
    assert tidy("a\ud83d \n::error::\x00b\u2028c") == "a ::error:: b c" and len(tidy("x" * 200_000)) == MAX_TEXT
    assert [real_date(d) for d in ("2026-12-31", "2026-12-99", "2026-12", "20261231", "")] == ["2026-12-31", "", "", "", ""]
    assert tidied(row(" m\n", release="2026-12-99", run_date="2026-12-01")) == row("m", run_date="2026-12-01")


# --- the store ------------------------------------------------------------------


def test_store_keeps_rows(tmp_path):
    store = Store(tmp_path)
    assert store.rows("x") == []
    rows = [row("m", score=0.123456, rank=1.59, name='a "name", with\nlines', run_date="2026-12-31")]
    store.keep("x", rows, [Known("m", "M")], {"fetched": DAY})
    again = Store(tmp_path)
    assert again.rows("x") == rows and again.known("x") == [Known("m", "M")] and again.about("x")["fetched"] == DAY
    (tmp_path / "x.csv").write_text((tmp_path / "x.csv").read_text().replace("0.123456", "0.923456"))
    with pytest.raises(SourceError, match="do not match"):
        again.rows("x")
    (tmp_path / "x.csv").unlink()
    with pytest.raises(SourceError, match="missing"):
        again.rows("x")


# --- the baseline ---------------------------------------------------------------

BASELINE = Path(__file__).resolve().parent.parent / "data" / "baseline"


@functools.cache
def baseline_rows():
    """The committed part of the baseline."""
    p = baseline.pins()
    return baseline.verified(gzip.decompress((BASELINE / p["file"]).read_bytes()), p, p["file"])


def test_committed_baseline():
    """The committed file is the pinned one, and holds nothing of Artificial Analysis."""
    p = baseline.pins()
    rows = baseline_rows()
    names = {r["benchmark"] for r in rows}
    assert not names & set(p["carried"]["benchmarks"]) and not any(n.startswith("aa-") for n in names)
    assert {r["harness"] for r in rows} == {"published", "vals-ai"}
    assert len(rows) + p["carried"]["rows"] == 9822
    assert names | set(p["carried"]["benchmarks"]) == set(p["order"])


def site_document(new_format):
    """The site's data with two carried scores, one of another board, one added live and one estimate."""
    measured = {"s": "m", **({"d": "benchlm", "t": "2026-12-31"} if new_format else {})}
    scores = [{"m": 1, "b": 1, "v": 0.5, **measured}, {"m": 2, "b": 1, "v": 0.25, **measured}, {"m": 1, "b": 2, "v": 0.9, **measured},
              {"m": 3, "b": 1, "v": 0.7, "s": "e", "sd": 0.04, "via": {}}]
    if new_format:
        scores.append({"m": 3, "b": 1, "v": 0.8, "s": "m", "d": "models-dev", "t": "2027-01-02"})
    board = {"capability": "math", "harness": "artificial-analysis", "source_url": "https://benchlm.ai/b", "description": None}
    return {"benchmarks": [{"id": 1, "key": "aa-x/current", "label": "AA-X", "featured": new_format, **board},
                           {"id": 2, "key": "x/current", "label": "X", "featured": False, **board}],
            "models": [{"id": i, "slug": f"m-{i}", "name": f"M {i}"} for i in (1, 2, 3)], "scores": scores}


@pytest.fixture()
def pinned(monkeypatch, tmp_path):
    """A baseline of one committed and two carried scores, with its pins."""
    frozen = "2026-12-31"
    values = lambda m, b, v, harness: dict(zip(baseline.FIELDS, (  # noqa: E731
        f"m-{m}", f"M {m}", "", b, "current", b.upper(), "", "math", "fraction", harness, f"{v:.6f}", "https://benchlm.ai/b", frozen, "")))
    committed = [values(1, "x", 0.9, "artificial-analysis")]
    carried = [values(1, "aa-x", 0.5, "artificial-analysis"), values(2, "aa-x", 0.25, "artificial-analysis")]
    dump = lambda rows: to_csv(rows, baseline.FIELDS, "\r\n")  # noqa: E731
    sha = lambda rows: hashlib.sha256(dump(rows)).hexdigest()  # noqa: E731
    pins = {"frozen": frozen, "file": "b.csv.gz", "sha256": sha(committed), "rows": 1, "order": ["aa-x", "x"],
            "full_sha256": sha([carried[0], committed[0], carried[1]]),
            "carried": {"url": "https://benchgap.net/data/benchgap.json", "sha256": sha(carried), "rows": 2,
                        "benchmarks": ["aa-x"], "featured": []}}
    monkeypatch.setattr(baseline, "pins", lambda: pins)
    (tmp_path / "b.csv.gz").write_bytes(gzip.compress(dump(committed)))
    return tmp_path


def site(document):
    return SimpleNamespace(get=lambda url, **_: Response(url, json.dumps(document).encode(), {}))


@pytest.mark.parametrize("new_format", [False, True])
def test_carried_boards_come_back_from_the_site(pinned, new_format):
    """Before and after the site's scores name their source: only the frozen ones are read, whatever
    was added to a board since, and whichever boards the site features now."""
    baseline.carry(site(site_document(new_format)), pinned)
    rows = baseline.load(pinned, pinned)
    assert [(r["model_slug"], r["benchmark"], r["score"]) for r in rows] == [
        ("m-1", "aa-x", "0.500000"), ("m-1", "x", "0.900000"), ("m-2", "aa-x", "0.250000")]
    assert baseline.site_estimates(pinned) == {("m-3", "aa-x"): (0.7, 0.04)}
    assert baseline.site_estimates(pinned / "none") == {}


def test_changed_carried_boards_are_refused(pinned):
    with pytest.raises(SourceError, match="missing"):
        baseline.load(pinned, pinned)
    baseline.carry(site(site_document(True)), pinned)
    for change in (lambda d: d["scores"][0].update(v=0.51), lambda d: d["scores"].pop(0),
                   lambda d: d["scores"].append({"m": 3, "b": 1, "v": 0.1, "s": "m"})):
        document = site_document(True)
        change(document)
        with pytest.raises(SourceError):
            baseline.carry(site(document), pinned)
    assert len(baseline.load(pinned, pinned)) == 3      # the good copy is still there
    (pinned / baseline.CARRIED_FILE).write_bytes(b"cut off")
    with pytest.raises(SourceError):
        baseline.load(pinned, pinned)


# --- names ----------------------------------------------------------------------


@pytest.fixture(scope="module")
def site_models():
    return dict.fromkeys((r["model_slug"], r["model_name"]) for r in baseline_rows())


@pytest.fixture()
def identity(site_models):
    return Identity(site_models, baseline.releases(BASELINE))


def test_alias_tables(identity):
    # every name leads to a model of the site (some are only on the carried boards), and no name is on both lists
    only_carried = {"claude-3-haiku", "gemini-1-0-pro", "kimi-3-2-flash", "mistral-small-4", "nova-pro", "o1-preview", "o3-pro"}
    for path in (baseline.resources.files("benchgap.sources") / "aliases").iterdir():
        wrong = check_table(json.loads(path.read_text(encoding="utf-8")), identity.names)
        assert not [w for w in wrong if w.removeprefix("no such model: ") not in only_carried], path


def test_resolve(identity):
    slug = lambda name, sid="other", **more: identity.resolve(name, sid, **more).slug  # noqa: E731
    for name in ("claude-opus-5-5-fallback_max", "gpt-6-astra_promax", "hy4-fp8-modal_high", "deepseek-v4-pro_max",
                 "gemma-4-31B-it-self-hosted", "gpt-6-astra-preview", "glm-5-9"):
        assert slug(name) is None, name
    assert slug("deepseek-v4-pro-0813_max") == "deepseek-v4-pro"
    assert slug("kimi-k3.1-pro-together_max") == "kimi-3-1-pro"
    assert slug("gemini-3.1-pro-preview_high") == "gemini-3-1-pro"
    assert slug("gpt-5.4-mini-2026-03-17_xhigh") == "gpt-5-4-mini"
    assert slug("meta/muse-wonder-1.0") == "muse-wonder"
    # the site has two models for its plain and its thinking mode: only a source's own table may say which
    assert identity.resolve("claude-opus-4-6", "other").status == "held" and slug("claude-opus-4-6_32K", "epoch") == "claude-opus-4-6"
    assert slug("Qwen3-32B", "epoch") == "qwen3-32b-reasoning" and slug("Qwen3-32B_none", "epoch") == "qwen3-32b"
    # a match that does not fit what the source says of the model is held
    assert slug("gpt-6-astra", publisher="OpenAI") == "gpt-6-astra"
    assert identity.resolve("gpt-6-astra", "other", publisher="Google").status == "held"
    known = next(s for s in identity.releases if s not in identity.shared["date_exceptions"] and s in identity.names
                 and identity.resolve(s, "other").slug)
    assert identity.resolve(known, "other", release="2020-01-01").status == "held"


def test_names():
    assert split_effort("org/model-x_59K") == ("model-x", "59K") and key("GPT-6.1 Sol") == "gpt-6-1-sol"
    assert loose("glm-5-1") != loose("glm-5") and loose("muse-wonder-1-0") == loose("muse-wonder")
    assert display_name("", "glm-6.1") == "GLM-6.1" and display_name("Kimi K4 (latest)", "x") == "Kimi K4"


def create(identity, *rows, known=(), independent=True, first_seen="", today=DAY):
    return identity.create([("epoch", r) for r in rows], list(known), independent, first_seen, today)


def test_new_models(identity):
    new = lambda b, **more: row("gpt-9-nova_max", b, **{"release": "2027-01-01", "publisher": "OpenAI", "name": "GPT-9 Nova", **more})  # noqa: E731
    fields = create(identity, new("a"), new("b"))
    assert fields == {"slug": "gpt-9-nova", "name": "GPT-9 Nova", "release": "2027-01-01", "release_basis": "", "source": "epoch", "created": DAY}
    assert identity.resolve("gpt-9-nova_low", "vals").slug == "gpt-9-nova"      # the other sources know it now


@pytest.mark.parametrize("model, more, why", [
    ("gpt-9-nova", {"release": "2026-05-05"}, "released on"),                   # the site could have had it
    ("gpt-9-nova", {"release": "2027-02-01"}, "released on"),
    ("gpt-9-nova", {"release": ""}, "no release date"),
    ("gpt-9-nova", {"publisher": "Google"}, "does not look like"),
    ("gpt-9-nova", {"publisher": ""}, "does not look like"),
    ("gpt-9-preview", {}, "snapshot"), ("gpt-9-2027-01-01", {}, "snapshot"), ("gpt-9-fp8", {}, "snapshot"),
    ("gpt-9-nova", {"name": "GPT-9 <img src=x onerror=alert(1)>"}, "not a model's name"),
    ("gpt-6astra", {}, "written differently"), ("gpt-6-0-astra", {}, "close to"), ("gpt 9!", {}, "not a model's id"),
])
def test_unsafe_names_wait_for_a_person(identity, model, more, why):
    about = {"release": "2027-01-01", "publisher": "OpenAI", **more}
    made = create(identity, row(model, "a", **about), row(model, "b", **about))
    assert isinstance(made, str) and why in made, made


def test_one_sources_spelling_does_not_keep_a_new_model_out(identity):
    """Bug Hunt Bench writes 'Grok 5', and comes before Vals AI's 'grok/grok-5'."""
    about = {"release": "2027-01-01", "publisher": "xAI"}
    hunt, clean = row("Grok 9", "a", name="Grok 9", publisher="xAI"), [row("grok/grok-9", b, **about) for b in "bc"]
    assert create(identity, hunt, *clean)["slug"] == "grok-9"
    alone = row("Grok 10", "a", name="Grok 10", publisher="xAI")
    made = create(identity, alone, known=[("models-dev", Known("xai/grok-10", "Grok 10", "2027-01-01", "xAI"))])    # from it alone, too
    assert (made["slug"], made["name"]) == ("grok-10", "Grok 10") and identity.resolve("Grok 10", "other").slug == "grok-10"


def test_a_model_of_the_last_days_of_the_baseline(identity):
    """Released before the baseline's end, but no source had it then: it is as new as the others."""
    rows = [row("gemini-9-argon", b, release="2026-12-30", publisher="Google") for b in "ab"]
    assert "released on" in create(identity, *rows)                                 # there from the start: a known gap
    assert "released on" in create(identity, *rows, first_seen="2027-03-01", today="2027-03-02")
    assert create(identity, *rows, first_seen=NEXT, today=NEXT)["release"] == "2026-12-30"


def test_models_of_the_carried_boards_only_are_known_without_them():
    """Their live scores resolve also where the carried boards are not read."""
    alone = Identity([])
    assert alone.resolve("moonshotai/kimi-k3.2-flash", "models-dev").slug == "kimi-3-2-flash"
    assert all(real_date(alone.releases[slug]) for slug in alone.shared["approved_models"])


def test_new_models_need_two_benchmarks_or_a_second_source(identity):
    one = row("gpt-9-nova", "a", release="2027-01-01", publisher="OpenAI")
    assert "only 1 benchmark" in create(identity, one)
    second = [("models-dev", Known("openai/gpt-9-nova", "GPT-9 Nova"))]
    assert "only 1 benchmark" in create(identity, one, known=second, independent=False)
    assert create(identity, one, known=second)["name"] == "GPT-9 Nova"


def test_new_model_without_a_date(identity):
    rows = [row("gpt-9-nova", b, publisher="OpenAI") for b in "ab"]
    assert "no release date" in create(identity, *rows, first_seen=DAY, independent=False)
    made = create(identity, *rows, first_seen=DAY, today=NEXT)
    assert made["release"] == DAY and made["release_basis"] == "first seen"
    assert identity.resolve("gpt-9-nova", "vals", release="2026-09-01").slug    # no date of its own to contradict


def test_capability_rules():
    for name, want in {"Terminal-Bench 5.0": "agentic-terminal", "SWE-bench Ultra": "coding", "FrontierMath v3": "math", "MMMU-Pro 2": "vision",
                       "GPQA Hard": "knowledge", "Chess Puzzles": "general", "OSWorld 3": "agentic-tool"}.items():
        assert capability(name) == want, name


# --- the daily run, with made-up sources ----------------------------------------


class World:
    """A frozen baseline of two boards and ten models, and sources that answer with what a test gives them."""

    def __init__(self, tmp_path, monkeypatch):
        self.store, self.rows, self.sources = Store(tmp_path / "sources"), {}, {}
        self.frozen = [{**dict.fromkeys(baseline.FIELDS, ""), "model_slug": f"m-{i}", "model_name": f"M {i}", "benchmark": b, "version": "current",
                        "label": b, "capability": "math", "unit": "fraction", "harness": "published", "score": f"{0.3 + i / 100:.6f}",
                        "source_url": "https://benchlm.ai/b", "retrieved_at": "2026-12-31"} for i in range(10) for b in ("closed", "ours")]
        entry = {"frozen": None, "enabled": True, "license": "", "name": ""}
        tiers = {"benchlm": "archived", "owner": "independent", "runner": "independent", "maker": "vendor-reported"}
        entries = {sid: {"id": sid, **entry, "tier": t, "frozen": "2026-12-31" if sid == "benchlm" else None} for sid, t in tiers.items()}
        for sid in ("owner", "runner", "maker"):
            self.rows[sid] = []
            self.sources[sid] = SimpleNamespace(ID=sid, MIN_ROWS=1, CONTINUES={"ours"} if sid == "owner" else set(), BOARDS={}, fetch=self._fetch(sid))
        for module in (run, merge, publish):
            monkeypatch.setattr(module, "adapters", lambda: self.sources)
        for module in (merge, report):
            monkeypatch.setattr(module, "registry", lambda: entries)
        monkeypatch.setattr(baseline, "pins", lambda: {"carried": {"benchmarks": ["carried"]}})

    def _fetch(self, sid):
        def fetch(client, context):
            rows = self.rows[sid]
            return rows(context) if callable(rows) else rows
        return fetch

    def identity(self):
        return Identity({(r["model_slug"], r["model_name"]) for r in self.frozen}, {}, self.store.table("models.csv"),
                        {"shared": {"accept": {}, "deny": {"m-3-fp8": "another build"}, "thinking_split": {}, "date_exceptions": [],
                                    "publishers": {"openai": "openai"}}, **{s: {} for s in self.sources}})

    def fetch(self, day=DAY, **options):
        return run.fetch(self.store, Client(), self.frozen, self.identity(), day, **options)

    def merge(self, day=DAY):
        return merge.merge(self.store, self.frozen, self.identity(), day)

    def scores(self, day=DAY):
        return {(r["model_slug"], r["benchmark"]): (float(r["score"]), r["data_source"], r["tier"]) for r in self.merge(day).rows}


@pytest.fixture()
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


def same_as_frozen(benchmark, models=range(10), shift=0.0):
    return [row(f"m-{i}", benchmark, round(0.3 + i / 100 + shift, 6)) for i in models]


def test_a_failing_source_does_not_stop_the_others(world):
    world.rows.update(owner=same_as_frozen("ours"), maker=same_as_frozen("closed"))
    assert world.fetch() == {"runner": "no rows"}

    def broken(context):
        raise KeyError("their format changed")

    world.rows.update(owner=broken, runner=same_as_frozen("closed"))
    assert list(world.fetch(NEXT)) == ["owner"]
    assert len(world.store.rows("owner")) == 10 and world.store.about("owner")["fetched"] == DAY
    assert {r.retrieved_at for r in world.store.rows("owner")} == {DAY}
    assert any("their format changed" in p for p in run.problems(world.store, NEXT))
    world.rows["owner"] = same_as_frozen("ours")
    assert world.fetch(NEXT) == {} and run.problems(world.store, NEXT) == []


def test_an_old_row_handed_on_keeps_its_date(world):
    world.rows["owner"] = same_as_frozen("ours")
    world.fetch()
    world.rows["owner"] = lambda context: same_as_frozen("ours", range(9)) + context.last_good[9:]
    world.fetch(NEXT)
    assert [r.retrieved_at for r in world.store.rows("owner")] == [NEXT] * 9 + [DAY]


def test_a_failing_board_keeps_its_last_rows(world):
    world.rows["owner"] = same_as_frozen("ours") + same_as_frozen("closed")
    world.fetch()

    def one_fails(context):
        context.fail("closed", "no table on the page")
        return same_as_frozen("ours", shift=0.01)

    world.rows["owner"] = one_fails
    assert "no table on the page" in world.fetch(NEXT)["owner"]
    assert {(r.benchmark, r.retrieved_at) for r in world.store.rows("owner")} == {("ours", NEXT), ("closed", DAY)}


def test_a_broken_text_does_not_stop_the_run(world):
    """Half a character cannot be saved, and a field of more than 131,072 characters cannot be read back."""
    def broken(context):
        context.review("version 5 \ud83d", "new\n::stop-commands::x")
        context.models.append(Known("gpt-9 \udc00", "x" * 200_000))
        return [row(r.model, "ours", r.score, setting="y" * 200_000) for r in same_as_frozen("ours")]

    def fails(context):
        raise SourceError("https://x: fatal\n::error title=x::\ud83d")

    world.rows.update(owner=broken, runner=fails, maker=same_as_frozen("closed"))
    errors = world.fetch()
    assert errors == {"runner": "https://x: fatal ::error title=x::"}       # one line: no command to GitHub Actions
    assert Store(world.store.root).about("runner")["error"]["why"] == errors["runner"]
    assert world.merge().used["owner"] == 10
    text = report.report(world.store, world.merge(), DAY)
    assert "\n::" not in text and text.encode()


def test_a_file_that_cannot_be_read_leaves_its_source_out(world, monkeypatch):
    world.rows.update(owner=same_as_frozen("ours"), maker=same_as_frozen("closed"))
    world.fetch()
    read = Store.rows
    monkeypatch.setattr(Store, "rows", lambda self, sid: read(self, sid) if sid != "maker" else (_ for _ in ()).throw(csv.Error("field too large")))
    merged = world.merge()
    assert merged.used["owner"] == 10 and ("maker", "the whole source", "Error: field too large") in merged.reviews


def test_a_board_that_is_gone_is_archived_not_deleted(world):
    """Without a word from the adapter it fails, and a person who accepts that closes it."""
    board = {"new": Board("New", "math", PAGE, "", "published")}
    world.sources["runner"].BOARDS = board
    for n in (10, 6):       # a small one too
        world.rows["runner"] = same_as_frozen("new", range(n)) + same_as_frozen("closed")
        world.fetch(accept=["runner"])
        publish.loaded(world.store, DAY)
        world.rows["runner"] = same_as_frozen("closed")
        assert world.fetch(NEXT)["runner"] == "new: no scores any more"
        assert world.scores(NEXT)["m-1", "new"] == (0.31, "runner", "independent")
        assert "runner" not in world.fetch(NEXT, accept=["runner"])
        assert world.scores(NEXT)["m-1", "new"] == (0.31, "runner", "archived")
        assert "runner" not in world.fetch("2027-01-04") and world.scores(NEXT)["m-1", "new"][2] == "archived"

    def unreadable(context):        # a closed board cannot fail
        context.fail("new", "HTTP 404")
        return same_as_frozen("closed")

    world.rows["runner"] = unreadable
    assert "runner" not in world.fetch("2027-01-05") and world.scores(NEXT)["m-1", "new"][2] == "archived"


def test_a_closed_board_that_comes_back_broken_stays_closed(world):
    world.sources["runner"].BOARDS = {"new": Board("New", "math", PAGE, "", "published")}
    full = same_as_frozen("closed", range(10)) + same_as_frozen("ours", range(10))
    world.rows["runner"] = same_as_frozen("new") + full
    world.fetch()
    world.rows["runner"] = full
    world.fetch(NEXT, accept=["runner"])
    for day, back in (("2027-01-04", same_as_frozen("new", range(3))), ("2027-01-05", [row("m-1", "new", 57)]), ("2027-01-06", [])):
        world.rows["runner"] = back + full
        assert "runner" not in world.fetch(day)
        assert world.scores(day)["m-1", "new"] == (0.31, "runner", "archived")
    world.rows["runner"] = same_as_frozen("new") + full         # whole again: open again
    assert "runner" not in world.fetch("2027-01-07") and world.scores("2027-01-07")["m-1", "new"][2] == "independent"


def test_the_only_board_of_a_source_can_be_closed(world):
    world.sources["runner"].BOARDS = {"new": Board("New", "math", PAGE, "", "published")}
    world.rows["runner"] = same_as_frozen("new")
    world.fetch()
    world.rows["runner"] = []
    assert "runner" in world.fetch(NEXT)
    for day, accept in ((NEXT, ["runner"]), ("2027-01-04", [])):
        assert "runner" not in world.fetch(day, accept=accept)
        assert world.scores(day)["m-1", "new"] == (0.31, "runner", "archived")


def test_a_board_that_failed_for_long_is_told_once_a_week(world):
    world.sources["runner"].BOARDS = {"new": Board("New", "math", PAGE, "", "published")}
    about = world.store.about("runner")
    about |= {"fetched": "2027-03-01", "changed": "2027-03-01", "failed": {"new": "gone"}, "failed_since": {"new": "2027-01-01"}}
    told = ["runner: new: archived, failing since 2027-01-01: gone" in run.problems(world.store, f"2027-03-{d:02}") for d in range(1, 15)]
    assert sum(told) == 2


def test_a_closed_board_is_told(world):
    world.sources["runner"].BOARDS = {"new": Board("New", "math", PAGE, "", "published")}
    world.rows["runner"] = same_as_frozen("new")
    world.fetch()
    world.merge()
    publish.loaded(world.store, DAY)
    world.rows["runner"] = lambda context: context.close("new", "superseded") or same_as_frozen("new")
    world.fetch(NEXT)
    merged = world.merge(NEXT)
    assert [(c["change"], c["benchmark"]) for c in merged.changes] == [("closed benchmark", "new")]
    text = report.report(world.store, merged, NEXT)
    assert "new is closed, and archived on the site: superseded" in text and "| closed benchmark |" in text
    publish.loaded(world.store, NEXT)
    world.fetch("2027-01-04")
    assert not world.merge("2027-01-04").changes and not world.store.about("runner")["warnings"]     # once


def test_a_model_renamed_in_a_source_is_told(world, capsys):
    boards = [f"new-{i}" for i in range(4)]
    world.sources["runner"].BOARDS = {b: Board(b, "math", PAGE, "", "published") for b in boards}
    world.rows["runner"] = [r for b in boards for r in same_as_frozen(b)]
    world.fetch()
    world.merge()
    publish.loaded(world.store, DAY)
    world.rows["runner"] = [replace(r, model="m-1-20261221") if r.model == "m-1" else r for r in world.rows["runner"]]
    assert "runner" not in world.fetch(NEXT)
    merged = world.merge(NEXT)
    assert ("runner", "m-1", "4 scores of it at the last load, 0 now: renamed or withdrawn?") in merged.reviews
    assert "runner: m-1" in capsys.readouterr().err


def test_an_unknown_source_is_refused(monkeypatch):
    monkeypatch.setattr(run, "fetch", lambda *_: pytest.fail("fetched"))
    for option in ("--accept", "--only"):
        with pytest.raises(SystemExit, match="no source 'Epohc'"):
            cli.main(["sources", "fetch", option, "Epohc"])


def test_big_changes_are_accepted_by_hand_only(world):
    world.rows["owner"] = same_as_frozen("ours")
    world.fetch()
    world.rows["owner"] = same_as_frozen("ours", shift=0.3)
    assert "scores moved" in world.fetch(NEXT)["owner"]
    assert world.scores()["m-0", "ours"][0] == 0.3
    assert "owner" not in world.fetch(NEXT, accept=["owner"])
    assert world.scores()["m-0", "ours"][0] == 0.6
    world.rows["owner"] = [row("m-0", "ours", 57.0)]        # a wrong row never is
    assert "not a fraction" in world.fetch(NEXT, accept=["owner"])["owner"]


def test_stale_sources_are_problems(world):
    for sid in world.sources:
        world.rows[sid] = same_as_frozen("ours")
    world.fetch()
    assert run.problems(world.store, "2027-01-09") == []
    late = run.problems(world.store, "2027-01-10")
    assert late == [f"no source had a changed value for 8 days (since {DAY})"]
    assert sum("STALE" in p for p in run.problems(world.store, "2027-01-17")) == 3


def test_a_source_that_loses_a_little_every_day_is_noticed(world):
    world.rows |= {sid: same_as_frozen("ours") for sid in world.sources}
    first = [*same_as_frozen("closed"), *same_as_frozen("ours"), *(row(f"x-{i}", "ours", 0.5) for i in range(80))]
    told = []
    for i in range(4):
        world.rows["owner"] = first[:100 - 8 * i]
        world.fetch(f"2027-01-0{i + 1}")
        told.append([w for w in world.store.about("owner")["warnings"] if "losing some" in w])
    assert told == [[], [], [], ["76 rows, 100 within the last 30 days: is it losing some every day?"]]


def test_a_dead_source_is_archived(world):
    for sid in world.sources:
        world.rows[sid] = same_as_frozen("ours") if sid == "owner" else same_as_frozen("closed")
    world.fetch()
    assert world.scores("2027-01-20")["m-1", "ours"][1:] == ("owner", "independent")
    late = "2027-02-20"
    assert world.scores(late)["m-1", "ours"][1:] == ("owner", "archived")
    told = [any(p.startswith("owner: archived") for p in run.problems(world.store, f"2027-02-{d}")) for d in range(10, 24)]
    assert sum(told) == 2       # once a week
    assert "archived: no good fetch since" in "\n".join(report.status(world.store, day=late))


def test_a_bad_row_and_a_wrong_unit_keep_the_last_score(world):
    world.rows |= {sid: same_as_frozen("ours") for sid in world.sources}
    world.fetch()
    rows = same_as_frozen("ours")
    world.rows["owner"] = [row("m-0", "ours", 57), row("m-1", "ours", 0.0031), *rows[2:]]
    assert world.fetch(NEXT) == {}
    assert {r.model: r.score for r in world.store.rows("owner")} == {r.model: r.score for r in rows}
    found = [p for p in run.problems(world.store, NEXT) if p.startswith("owner")]
    assert len(found) == 2 and any("another unit?" in p for p in found) and any("not a fraction" in p for p in found)


def test_merge_precedence(world):
    world.rows.update(
        owner=[row("m-1", "ours", 0.35), row("m-1", "new", 0.1), row("m-3-fp8", "ours", 0.9)],
        runner=[*same_as_frozen("closed", range(6)), row("m-6", "closed", 0.9), row("m-1", "ours", 0.99), *same_as_frozen("new")],
        maker=[row("m-1", "new", 0.77), row("m-2", "new", 0.78)],
    )
    world.sources["runner"].BOARDS = {"new": Board("New", "math", PAGE, "", "published")}
    world.sources["owner"].fetch = lambda client, context: world.rows["owner"][:1] + world.rows["owner"][2:]
    world.frozen = [r for r in world.frozen if (r["model_slug"], r["benchmark"]) != ("m-9", "closed")]
    world.rows["runner"].append(row("m-9", "closed", 0.95, tier="vendor-reported"))
    world.fetch()
    scores = world.scores()
    assert scores["m-1", "ours"] == (0.35, "owner", "independent")      # continued: the live score replaces the frozen
    assert scores["m-2", "ours"] == (0.32, "benchlm", "archived")       # ... where there is one
    assert scores["m-6", "closed"] == (0.36, "benchlm", "archived")     # not continued: the frozen score stays
    assert scores["m-9", "closed"] == (0.95, "runner", "vendor-reported")   # ... and what was missing is added
    assert scores["m-1", "new"] == (0.31, "runner", "independent")
    assert scores["m-3", "ours"][1] == "benchlm"                        # a denied build never reaches the model
    order = [(r["data_source"], r["model_slug"]) for r in world.merge().rows]
    assert order[:19] == [*[("benchlm", f"m-{i // 2}") for i in range(2)], ("benchlm", "m-1"), ("owner", "m-1"), *order[4:19]]
    text = report.report(world.store, world.merge(), DAY)
    assert "another build" in text and "| owner |" in text


def test_a_continued_board_stays_live_whichever_source_comes_first(world):
    world.sources["owner"].CONTINUES, world.sources["runner"].CONTINUES = set(), {"ours"}
    world.rows.update(owner=same_as_frozen("ours"), runner=same_as_frozen("ours", shift=0.05))
    world.fetch()
    assert world.scores()["m-1", "ours"] == (0.36, "runner", "independent")


def test_makers_only_fill_gaps(world):
    """Of a third party's and a maker's score, the third party's is shown, whichever source comes first."""
    world.rows.update(maker=[row("m-1", "new", 0.9), row("m-5", "new", 0.8)], runner=same_as_frozen("new", range(5)))
    world.sources["runner"].BOARDS = {"new": Board("New", "math", PAGE, "", "published")}
    world.sources["maker"].fetch = lambda client, context: world.rows["maker"]
    world.sources = {sid: world.sources[sid] for sid in ("maker", "runner", "owner")}
    world.frozen.append({**world.frozen[0], "benchmark": "new"})     # known to the maker's check as a board of the site
    world.fetch(only="maker")
    world.frozen.pop()
    world.fetch(only="runner")
    scores = world.scores()
    assert scores["m-1", "new"] == (0.31, "runner", "independent") and scores["m-5", "new"] == (0.8, "maker", "vendor-reported")


def test_new_scores_far_from_the_estimate_are_reported(world):
    world.rows.update(owner=same_as_frozen("ours"), runner=same_as_frozen("closed"),
                      maker=[row(m, "closed", 0.5) for m in ("m-10", "m-11", "m-12")])
    world.frozen += [{**world.frozen[0], "model_slug": f"m-{i}", "model_name": f"M {i}", "benchmark": "other"} for i in (10, 11, 12)]
    world.fetch()
    estimates = {("m-10", "closed"): (0.7, 0.05), ("m-11", "closed"): (0.7, 0.11), ("m-12", "closed"): (0.6, 0.01), ("m-1", "closed"): (0.9, 0.01)}
    merged = merge.merge(world.store, world.frozen, world.identity(), DAY, estimates)
    assert merged.far == [("maker", "m-10", "closed", 0.5, 0.7, 0.05)]       # by 15 pp, and by twice its error
    assert "| maker | m-10 | closed | 0.5000 | 0.7000 | 0.0500 |" in report.report(world.store, merged, DAY)


def test_release_dates_come_from_the_sources(world):
    dated = lambda m, day: row(f"m-{m}", "ours", 0.3 + m / 100, release=day)  # noqa: E731
    world.rows["owner"] = [dated(1, "2026-10-01"), dated(2, "2026-10-01"), *same_as_frozen("ours", range(3, 10))]
    world.rows["runner"] = [dated(1, "2026-10-05"), dated(2, "2025-01-01")]
    world.fetch()
    got = {(r["model_slug"], r["release"]) for r in world.merge().rows}
    # on every board of m-1, the frozen ones too; the sources do not agree on m-2's
    assert {("m-1", "2026-10-01"), ("m-2", ""), ("m-9", "")} <= got and ("m-1", "") not in got


def test_withdrawn_scores_go(world):
    world.sources["runner"].BOARDS = {"new": Board("New", "math", PAGE, "", "published")}
    world.rows.update(owner=same_as_frozen("ours", shift=0.05), runner=same_as_frozen("new"))
    world.fetch()
    assert len(world.merge().changes) == 21     # ten changed, ten added, and the new benchmark
    publish.loaded(world.store, DAY)
    assert world.merge(NEXT).changes == []
    world.rows.update(owner=world.rows["owner"][1:], runner=world.rows["runner"][1:])
    world.fetch(NEXT)
    scores = world.scores(NEXT)
    assert ("m-0", "new") not in scores and scores["m-0", "ours"] == (0.3, "benchlm", "archived")
    log = [(c["change"], c["model"], c["benchmark"], c["before"], c["after"]) for c in world.merge(NEXT).changes]
    assert log == [("score removed", "m-0", "new", "0.300000", ""), ("score changed", "m-0", "ours", "0.350000", "0.300000")]
    assert publish.loaded(world.store, NEXT) == 2
    assert (world.store.root / "changes" / f"{NEXT}.csv").read_text().count("\n") == 3


def test_scores_found_wrong_are_left_out(world, monkeypatch):
    """withheld.json: the frozen score goes, and the same one from a source; another score of the model counts."""
    monkeypatch.setattr(baseline, "withheld", lambda: {("m-0", "ours"): "another model's", ("m-1", "ours"): "another model's",
                                                       ("gone", "ours"): "not there"})
    frozen = {r["model_slug"]: float(r["score"]) for r in world.frozen if r["benchmark"] == "ours"}
    rows = same_as_frozen("ours")
    world.rows["owner"] = [rows[0], replace(rows[1], score=rows[1].score + 0.1), *rows[2:]]
    world.fetch()
    scores, merged = world.scores(), world.merge()
    assert ("m-0", "ours") not in scores and scores["m-1", "ours"][0] == pytest.approx(frozen["m-1"] + 0.1)
    assert scores["m-2", "ours"][0] == frozen["m-2"] and len(scores) == len(world.frozen) - 1
    assert merged.withheld.keys() == {("m-0", "ours"), ("m-1", "ours")}
    assert "| m-0 | ours | another model's |" in report.report(world.store, merged, DAY)


def test_every_withheld_score_is_a_frozen_one():
    with gzip.open(Path(__file__).parent.parent / "data/baseline" / baseline.pins()["file"], "rt", encoding="utf-8") as f:
        frozen = {(r["model_slug"], r["benchmark"]) for r in csv.DictReader(f)}
    assert len(baseline.withheld()) == 49 and baseline.withheld().keys() <= frozen


def test_another_measurement_is_not_added(world):
    """A source whose scores differ from the frozen board's ran another test: none of them is added."""
    world.frozen = [r for r in world.frozen if (r["model_slug"], r["benchmark"]) != ("m-9", "closed")]
    world.rows["runner"] = same_as_frozen("closed", shift=0.08)
    world.fetch()
    merged = world.merge()
    assert ("runner", "closed", "0 of the 9 scores it shares with the site agree: nothing is added") in merged.reviews
    assert len(merged.rows) == 19


def test_new_boards(world):
    board = Board("Found", "general", PAGE, "", "published")

    def finds(models):
        def fetch(context):
            context.boards["found"] = board
            context.review("another", "in dollars")
            return same_as_frozen("found", range(models))
        return fetch

    world.rows["runner"] = finds(4)
    world.fetch()
    merged = world.merge()
    assert not merged.boards and {("runner", "another", "in dollars"), ("runner", "Found (found)", "only 4 of the site's models on it")} <= set(merged.reviews)
    world.rows["runner"] = finds(5)
    world.fetch(NEXT)
    merged = world.merge(NEXT)
    assert merged.boards == {"found": ("runner", board)}
    assert [c["benchmark"] for c in merged.changes if c["change"] == "new benchmark"] == ["found"]

    def closes(context):        # taken down: its scores stay, as archived
        context.close("found", "no longer run")
        return same_as_frozen("closed", range(5))

    world.rows["runner"] = closes
    assert "runner" not in world.fetch("2027-01-04")
    assert world.scores()["m-1", "found"] == (0.31, "runner", "archived")
    world.rows["runner"] = same_as_frozen("closed", range(5))
    assert "runner" not in world.fetch("2027-01-05") and world.scores()["m-1", "found"][2] == "archived"
    world.rows["runner"] = lambda context: finds(5)(context) + same_as_frozen("closed", range(5))
    assert "runner" not in world.fetch("2027-01-06")
    assert world.scores()["m-1", "found"][2] == "independent"       # open again


def test_a_new_model_appears(world):
    new = [row("gpt-9-nova", b, 0.5, publisher="OpenAI") for b in ("ours", "closed")]
    world.rows["owner"] = same_as_frozen("ours") + [row("gpt-8-old", b, 0.5, publisher="OpenAI") for b in ("ours", "closed")]
    world.fetch()
    assert not world.merge().created        # no date, and there before: not known to be new
    world.rows["owner"] = world.rows["owner"] + new
    world.fetch(NEXT)
    merged = world.merge(NEXT)
    assert [(c["slug"], c["release"], c["release_basis"]) for c in merged.created] == [("gpt-9-nova", NEXT, "first seen")]
    assert {r["release"] for r in merged.rows if r["model_slug"] == "gpt-9-nova"} == {NEXT}
    assert world.store.about("owner")["newest_model"] == "gpt-9-nova"
    again = world.merge("2027-01-04")       # created once, and the same the day after
    assert not again.created and again.rows == merged.rows


def test_nothing_reaches_the_carried_boards(world):
    world.frozen += [{**r, "benchmark": "carried"} for r in world.frozen if r["benchmark"] == "ours"]
    world.rows["owner"] = [row("m-1", "carried", 0.5)]
    assert "a benchmark of Artificial Analysis" in world.fetch()["owner"]


def test_merged_file_loads(world, tmp_path):
    world.sources["runner"].BOARDS = {"new": Board("New", "math", PAGE, "", "epoch-ai")}
    world.rows.update(owner=same_as_frozen("ours", shift=0.05), runner=same_as_frozen("new"))
    world.fetch()
    path = tmp_path / "scores.csv"
    path.write_bytes(to_csv([{**r, "data_source": {"owner": "epoch", "runner": "vals"}.get(r["data_source"], "benchlm")}
                             for r in world.merge().rows], merge.COLUMNS))
    conn = connect(tmp_path / "x.db")
    init_db(conn)
    assert ingest_csv(conn, path) == 30
    assert dict(conn.execute("SELECT tier, COUNT(*) FROM scores GROUP BY tier").fetchall()) == {"archived": 10, "independent": 20}


def test_load_guard(world, build):
    now = publish.check(world.store, build["conn"])
    assert now["measured"] == 1187 and now["estimated"] and now["listed"]
    publish.loaded(world.store, DAY)
    world.store.manifest["load"]["measured"] = 1300
    with pytest.raises(SourceError, match="measured: 1187, 1300 in the last load"):
        publish.check(world.store, build["conn"])
    publish.check(world.store, build["conn"], accept=True)


# --- Epoch AI -------------------------------------------------------------------

HEAD = ["Model version", epoch.SCORE, "Release date", "Organization", "Started at", "id", "notes"]


def archive(**files):
    """An archive like Epoch's: one good row in every file it must have, unless a file is given."""
    buf = io.BytesIO()
    line = "gpt-6-astra_max,0.5,2026-10-01,OpenAI,2026-10-02T10:00:00.000Z,abc,\n"
    with zipfile.ZipFile(buf, "w") as z:
        defaults = {name: ",".join(HEAD) + "\n" + line for name in [*epoch.CONTINUED, *epoch.NEW]}
        defaults["benchmark_metadata.csv"] = "benchmark,source_file,score_column,scale,superseded_by\n"
        defaults["model_metadata.csv"] = "model_version,model_group,date,organization\ngpt-6-astra_max,GPT-6 Astra (Oct 2026),2026-10-01,OpenAI\n"
        defaults["critpt_external.csv"] = b"\xff never read"
        for name, text in {**defaults, **{f"{k}.csv": v for k, v in files.items()}}.items():
            if text is not None:
                z.writestr(name, text)
    return buf.getvalue()


def fetch_epoch(body, **context):
    c, _, _ = client(Answer(body, {"ETag": '"v1"'}, epoch.URL))
    context = Context(today=DAY, **context)
    return epoch.fetch(c, context), context


def table(*lines):
    return "\ufeff" + ",".join(HEAD) + "\n" + "".join(line + "\n" for line in lines)


def test_epoch():
    rows, context = fetch_epoch(archive(chess_puzzles=table(
        "gpt-6-astra_high,0.9,2026-10-01,OpenAI,2026-12-01,a,", 'gpt-6-astra_max,0.4,2026-10-01,OpenAI,2026-10-02,b,"two\nlines"',
        "gpt-6-astra_max,0.6,2026-10-01,OpenAI,2026-10-03,c,", "gpt-6-astra_promax,1,2026-10-01,OpenAI,2026-10-03,d,",
        "glm-5_max,,,,,e,", "glm-5_low,0.3,,,,f,", "claude-x_59K,0.14,,,,g,", "claude-x,0.05,,,,h,")))
    chess = {r.model: r for r in best(rows) if r.benchmark == "chesspuzzles"}
    top = max((r for r in chess.values() if r.model.startswith("gpt")), key=lambda r: r.rank)
    assert (top.score, top.run_date, top.name, top.publisher) == (0.6, "2026-10-03", "GPT-6 Astra", "OpenAI")
    assert chess["claude-x_59K"].rank > chess["claude-x"].rank
    assert chess["glm-5_low"].held and not chess["claude-x"].held
    assert context.dropped == {"a pro mode, not the model itself": 1, "no score": 1}
    assert {r.benchmark for r in rows} == epoch.CONTINUES | epoch.BOARDS.keys() and not context.failed
    assert context.upstream == "v1" and [m.name for m in context.models] == ["GPT-6 Astra"]
    checks.valid(best(rows), epoch.CONTINUES | epoch.BOARDS.keys())


def test_epoch_low_effort_run_of_a_scored_model_is_not_held():
    body = archive(chess_puzzles=table("glm-5_low,0.3,,,,f,"))
    rows, _ = fetch_epoch(body, resolve=lambda name: "glm-5" if "glm" in name else None, baseline={("glm-5", "chesspuzzles"): 0.3})
    assert not any(r.held for r in rows)


def test_epoch_failures():
    with pytest.raises(SourceError):
        fetch_epoch(b"<html>try again later</html>")
    with pytest.raises(SourceError, match="benchmark_metadata.csv is not in the archive"):
        fetch_epoch(archive(benchmark_metadata=None))
    with pytest.raises(SourceError, match="never read"):
        epoch.table(None, "critpt_external.csv")
    rows, context = fetch_epoch(archive(chess_puzzles=None, ebr_bench="Model version,score\nx,1\n", mirrorcode=table("x,57,,,,a,"),
                                        spireclimb=table("x,n/a,,,,a,"), furniture_assembly=table("x,nan,,,,a,")))
    assert context.failed.keys() == {"chesspuzzles", "ebr-bench", "mirrorcode", "spireclimb", "furniture-assembly"}
    assert len(rows) == 7        # the other boards are read


def test_epoch_new_boards():
    meta = "benchmark,source_file,score_column,scale,superseded_by\n" + "".join(f"{line}\n" for line in (
        f"FrontierCode Agents-Private,frontier_code.csv,{epoch.SCORE},1.0,", f"Elo Arena,elo_arena.csv,{epoch.SCORE},400,",
        f"Chess Puzzles,chess_puzzles.csv,{epoch.SCORE},1.0,Chess Puzzles v3", "MATH level 5,math_level_5.csv,x,1.0,"))
    line = table("gpt-6-astra_max,0.5,,,,a,")
    rows, context = fetch_epoch(archive(benchmark_metadata=meta, frontier_code=line, elo_arena=line, mystery=line, math_level_5=line))
    assert context.boards.keys() == {"epoch-frontier-code"} and context.boards["epoch-frontier-code"].label == "FrontierCode Agents (Epoch AI)"
    assert any(r.benchmark == "epoch-frontier-code" for r in rows)
    assert context.reviews.keys() == {"Epoch's file elo_arena.csv", "Epoch's file mystery.csv"}
    assert context.closed == {"chesspuzzles": "superseded by Chess Puzzles v3"}


def test_epoch_boards_that_are_closed_later():
    """A board found in its archive is closed like those the adapter names, when its file is superseded or gone."""
    meta = lambda superseded="", scale="1.0", *more: "benchmark,source_file,score_column,scale,superseded_by\n" + "".join(  # noqa: E731
        f"{line}\n" for line in (f"New Reasoning,new_reasoning.csv,{epoch.SCORE},{scale},{superseded}", *more))
    line = table("gpt-6-astra_max,0.5,,,,a,")
    name = "epoch-new-reasoning"
    first, context = fetch_epoch(archive(benchmark_metadata=meta(), new_reasoning=line))
    assert name in context.boards and not context.closed

    rows, context = fetch_epoch(archive(benchmark_metadata=meta("v2"), new_reasoning=line), last_good=first)
    assert context.closed == {name: "superseded by v2"} and any(r.benchmark == name for r in rows) and not context.failed
    _, context = fetch_epoch(archive(benchmark_metadata=meta("v2"), new_reasoning=line))      # one it never had is not added
    assert not context.closed and "Epoch's file new_reasoning.csv" in context.reviews

    _, context = fetch_epoch(archive(mirrorcode=None), last_good=first)        # neither file nor description
    assert context.closed.keys() == {name, "mirrorcode"} and not context.failed
    _, context = fetch_epoch(archive(benchmark_metadata=meta("", "400"), new_reasoning=line), last_good=first)
    assert context.failed == {name: f"score {epoch.SCORE!r}, scale 400"} and not context.closed
    _, context = fetch_epoch(archive(mirrorcode=None, new_reasoning=line, benchmark_metadata=meta(
        "", "1.0", f"MirrorCode,mirrorcode.csv,{epoch.SCORE},1.0,")), last_good=first)
    assert context.failed.keys() == {"mirrorcode"} and not context.closed      # described, but not there: a broken archive

    four = dict.fromkeys(("mirrorcode", "ebr_bench", "spireclimb", "chess_puzzles"))
    with pytest.raises(SourceError, match="gone at once"):
        fetch_epoch(archive(**four), last_good=first)


def test_epoch_reports_a_bad_run_at_the_highest_effort():
    rows, context = fetch_epoch(archive(chess_puzzles=table(
        "gpt-6-astra_max,0.80,,,,a,", "gpt-6-astra_xhigh,0.90,,,,b,", "glm-5_max,0.50,,,,c,", "glm-5_high,0.52,,,,d,")))
    assert context.reviews == {"gpt-6-astra on chesspuzzles": "80.0% at max effort is used, 90.0% at xhigh: a bad run?"}
    assert max((r for r in rows if r.model.startswith("gpt") and r.benchmark == "chesspuzzles"), key=order).score == 0.8     # the rule stays
