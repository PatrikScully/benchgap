"""What the jobs of .github/workflows/update-data.yml do with each other's work: the sources fetched
apart and the fits made apart give what one machine would, a wrong number is found, and no job has more than it needs."""
from __future__ import annotations

import csv
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from benchgap import shards, validate
from benchgap.cache import FitCache
from benchgap.cli import main
from benchgap.db import connect
from benchgap.fit import fit_mappings
from benchgap.sources import run
from benchgap.sources.store import Store
from test_sources import DAY, NEXT, same_as_frozen, world  # noqa: F401 (world: a fixture)

WORKFLOW = (Path(__file__).parent.parent / ".github/workflows/update-data.yml").read_text(encoding="utf-8")


# --- the sources, a machine each --------------------------------------------------


def fetched_apart(world, tmp_path, only, day):
    """Each source fetched on a copy of the store, as the 'fetch' jobs do. Returns their directories."""
    parts, whole = {}, world.store
    for sid in only:
        parts[sid] = tmp_path / f"part-{day}" / sid
        shutil.copytree(whole.root, parts[sid]) if whole.root.exists() else parts[sid].mkdir(parents=True)
        world.store = Store(parts[sid])
        world.fetch(day, only=sid)
    world.store = whole
    return parts


def files(root):
    return {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}


def test_sources_fetched_apart_are_as_fetched_together(world, tmp_path):
    world.rows |= {"owner": same_as_frozen("ours"), "runner": same_as_frozen("closed", shift=0.001), "maker": same_as_frozen("closed", range(3))}
    together = tmp_path / "together"
    parts = fetched_apart(world, tmp_path, world.sources, DAY)
    run.collect(world.store, parts, DAY)
    apart, world.store = world.store, Store(together)
    world.fetch(DAY)
    assert files(apart.root) == files(together)


def test_a_source_whose_job_was_lost_keeps_its_rows(world, tmp_path, capsys):
    world.rows |= {sid: same_as_frozen("ours" if sid == "owner" else "closed") for sid in world.sources}
    world.fetch(DAY)
    before = files(world.store.root)
    world.rows["runner"] = same_as_frozen("closed", shift=0.002)
    run.collect(world.store, fetched_apart(world, tmp_path, ["owner", "runner"], NEXT), NEXT)
    after = files(world.store.root)
    assert after["maker.csv"] == before["maker.csv"] and after["runner.csv"] != before["runner.csv"]
    assert world.store.about("maker")["error"]["why"] == "its job did not finish" and "error" not in world.store.about("owner")
    assert "maker" in capsys.readouterr().err


def test_a_source_whose_job_was_cut_off_is_not_good(world, tmp_path):
    """It hands over the copy it began with, where the last run's fetch is still a good one."""
    world.rows |= {sid: same_as_frozen("ours" if sid == "owner" else "closed") for sid in world.sources}
    world.fetch(DAY)
    parts = fetched_apart(world, tmp_path, ["owner", "runner"], NEXT)
    parts["maker"] = tmp_path / "untouched"
    shutil.copytree(world.store.root, parts["maker"])
    run.collect(world.store, parts, NEXT)
    assert [sid for sid in world.sources if "error" in world.store.about(sid)] == ["maker"]


def test_a_damaged_part_costs_only_its_source(world, tmp_path):
    world.rows |= {sid: same_as_frozen("ours" if sid == "owner" else "closed") for sid in world.sources}
    world.fetch(DAY)
    parts = fetched_apart(world, tmp_path, world.sources, NEXT)
    (parts["owner"] / "manifest.json").write_text('{"sources": {')
    (parts["runner"] / "runner.csv").write_text("cut o")
    run.collect(world.store, parts, NEXT)
    assert [sid for sid in world.sources if "error" in world.store.about(sid)] == ["owner", "runner"]
    assert all(len(world.store.rows(sid)) == 10 for sid in world.sources)


# --- the fits, split over machines --------------------------------------------------


def stored(conn):
    return [tuple(r) for r in conn.execute("SELECT from_version_id, to_version_id, method, params_json, metrics_json, n_points FROM mappings ORDER BY id")]


def test_fits_made_apart_are_as_made_together(writable_db, tmp_path):
    conn, cache = writable_db, tmp_path / "cache"
    together = stored(conn)
    todo = shards.missing(conn, "fit", FitCache(cache, "fit"))
    assert len(todo) >= 20
    # every fit is of one shard, and a shard whose time is over hands over what it has
    assert all(sum(shards.mine(k, i, 3) for i in (1, 2, 3)) == 1 for k in todo)
    made = [shards.fit(conn, "fit", i, 3, cache, tmp_path / f"part{i}", 600, jobs=2) for i in (1, 2, 3)]
    assert sum(m for m, _ in made) == len(todo) and all(left == 0 for _, left in made)
    assert shards.fit(conn, "fit", 1, 3, cache, tmp_path / "late", 0, jobs=2) == (0, made[0][0])
    # a part that is cut off in the middle costs only its fits
    (tmp_path / "part3" / "fit.json").write_text('{"abc": [')
    assert shards.merge(cache, [tmp_path / f"part{i}" for i in (1, 2, 3)] + [tmp_path / "late"])["fit"] == made[0][0] + made[1][0]
    assert len(shards.missing(conn, "fit", FitCache(cache, "fit"))) == made[2][0]
    fit_mappings(conn, cache=FitCache(cache, "fit"))
    assert stored(conn) == together


def test_shards_are_planned_by_the_work(writable_db, tmp_path):
    n = {k: len(shards.missing(writable_db, k, FitCache(None, k))) for k in shards.KINDS}
    plan = shards.plan(writable_db, tmp_path, per_shard=n["fit"], most=50)
    assert [p for p in plan if p["kind"] == "fit"] == [{"kind": "fit", "shard": "1/1"}]
    assert sum(p["kind"] == "crossfit" for p in plan) == -(-n["crossfit"] // n["fit"])
    assert len(shards.plan(writable_db, tmp_path, per_shard=1, most=6)) <= 6       # no more machines than allowed
    assert shards.plan(writable_db, tmp_path, per_shard=100 * sum(n.values()), most=16) == []      # not worth one


# --- the checks of a finished build --------------------------------------------------


@pytest.fixture()
def finished(gapfilled_db, tmp_path):
    conn = connect(tmp_path / "build.db")
    gapfilled_db.backup(conn)
    yield conn
    conn.close()


def failed(conn):
    return {c.what for c in validate.estimates(conn) if not c.ok}


def test_a_right_build_passes(finished):
    assert failed(finished) == set()


@pytest.mark.parametrize("sql, what", [
    ("UPDATE scores SET value = value * 0.99 WHERE id = (SELECT MAX(id) FROM scores WHERE source = 'gapfilled')", "every estimate"),
    ("UPDATE scores SET prediction_json = json_set(prediction_json, '$.method', 'guess') WHERE id = (SELECT MAX(id) FROM scores WHERE source = 'gapfilled')", "their calibration"),
    ("UPDATE scores SET mapping_id = (SELECT MIN(m.id) FROM mappings m WHERE m.id <> scores.mapping_id) WHERE id = (SELECT MAX(id) FROM scores WHERE mapping_id IS NOT NULL)", "their calibration"),
    ("DELETE FROM scores WHERE id = (SELECT MAX(id) FROM scores WHERE source = 'gapfilled')", "no estimate is missing"),
    ("UPDATE mappings SET metrics_json = json_set(metrics_json, '$.LOO_RMSE', 0.2) WHERE id = 1", "every calibration"),
    ("UPDATE mappings SET n_points = n_points + 1 WHERE id = 1", "every calibration"),
])
def test_a_wrong_number_is_found(finished, sql, what):
    assert finished.execute(sql).rowcount == 1
    assert any(w.startswith(what) for w in failed(finished))


def test_scores_that_are_not_the_seeds_are_found(finished, tmp_path):
    seed = tmp_path / "seed.csv"
    rows = [tuple(r) for r in finished.execute(
        "SELECT m.slug, b.name, v.version, v.harness, s.value, s.data_source, s.source_url, s.tier FROM scores s JOIN models m ON m.id = s.model_id"
        " JOIN benchmark_versions v ON v.id = s.version_id JOIN benchmarks b ON b.id = v.benchmark_id WHERE s.source = 'measured'")]
    with seed.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["model_slug", "benchmark", "version", "harness", "score", "data_source", "source_url", "tier"])
        w.writerows(rows)
    assert validate.measured(finished, seed)[0].ok
    finished.execute("DELETE FROM scores WHERE id = (SELECT MIN(id) FROM scores WHERE source = 'measured')")
    assert not validate.measured(finished, seed)[0].ok


# --- the workflow file ----------------------------------------------------------------


def jobs():
    body = WORKFLOW[WORKFLOW.index("\njobs:\n"):]
    parts = re.split(r"\n  ([a-z]+):\n", body)
    return dict(zip(parts[1::2], parts[2::2]))


def test_every_job_has_a_time_limit_and_only_one_has_secrets():
    assert list(jobs()) == ["prepare", "fetch", "merge", "fit", "accuracy", "build", "rehearse", "publish", "report"]
    for name, job in jobs().items():
        assert re.search(r"^    timeout-minutes: \d+", job, re.M), name
        assert ("secrets." in job) == ("contents: write" in job) == (name == "publish"), name
    assert "pull_request" not in re.sub(r"#.*", "", WORKFLOW)       # its runs could read the caches
    where = "!inputs.dry_run && github.repository == 'hollorol/benchgap' && github.ref == 'refs/heads/main'"
    assert where in jobs()["publish"] and where in jobs()["report"]


@pytest.mark.parametrize("code, verdict", [(0, "good"), (3, "bad"), (124, "unknown"), (137, "unknown"), (1, "broken"), (2, "broken")])
def test_a_broken_accuracy_test_is_not_one_out_of_time(tmp_path, code, verdict):
    case = re.search(r"case \$code in.*?esac", jobs()["accuracy"], re.S)[0]
    assert subprocess.run(["bash", "-c", f"code={code}; {case}"], check=True, capture_output=True, text=True).stdout.strip() == f"verdict={verdict}"
    assert re.search(r"broken\) error ", jobs()["report"]), "it has to fail the run"


def test_no_artifact_holds_the_merged_scores():
    """Anyone can download an artifact: the merged scores, the database and the carried boards are in the cache only."""
    for step in re.split(r"\n      - ", WORKFLOW):
        if "upload-artifact" in step:
            assert not re.search(r"dist|data/seed|data/carried|fit-cache|accuracy-cache", step), step


def test_what_is_restored_was_saved_with_the_same_paths():
    """A cache is found only by the same list of paths, whatever its key."""
    saved, restored = set(), set()
    for step in re.split(r"\n      - ", WORKFLOW):
        m = re.search(r"actions/cache(/restore|/save)?@.*?path: (\|\n(?: {12}[^\n]*\n)+|[^\n]*\n)", step + "\n", re.S)
        if m:
            paths = re.sub(r"[|\s]+", " ", m[2]).strip()
            saved |= {paths} if m[1] != "/restore" else set()
            restored |= {paths} if m[1] != "/save" else set()
    assert len(saved) >= 7 and restored == saved


def test_what_jobs_hand_over_is_of_one_attempt():
    """A saved cache cannot be replaced: with the run's id alone, a job run again would hand over its old result."""
    for name, job in jobs().items():
        for key in re.findall(r"^ +key: (.*)$", job, re.M):
            fixed = key.startswith(("carried-boards-2026-12-31", "composer-"))
            assert fixed or "run_attempt" in key or "outputs." in key, (name, key)
    assert all("-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT" in line for line in WORKFLOW.splitlines() if re.search(r'echo "(key|estimates)=', line))


def test_a_download_of_several_artifacts_does_not_depend_on_their_number():
    """download-artifact makes a directory for each only if there are two or more."""
    for step in re.split(r"\n      - ", WORKFLOW):
        if "pattern:" in step and "download-artifact" in step:
            assert "merge-multiple: true" in step, step


# --- the cross-capability fits, with a limited time --------------------------------------


def test_crossfit_stores_what_it_made_in_time(writable_db, tmp_path):
    path = tmp_path / "some.db"
    with connect(path) as copy:
        writable_db.backup(copy)
    count = lambda: copy.execute("SELECT COUNT(*) FROM cross_mappings").fetchone()[0]  # noqa: E731
    command = ["--db", str(path), "crossfit", "--cache", str(tmp_path / "cache"), "-j", "2", "--minutes"]
    n = len(shards.missing(copy, "crossfit", FitCache(None, "crossfit")))
    assert n
    with pytest.raises(SystemExit, match=f"{n} pairs are not fitted yet"):
        main([*command, "0.0000001"])
    assert count() == 0
    main([*command, "10"])
    made = [tuple(r) for r in copy.execute("SELECT from_version_id, to_version_id, method, params_json FROM cross_mappings ORDER BY 1, 2")]
    main(["--db", str(path), "crossfit", "-j", "2"])
    assert made and made == [tuple(r) for r in copy.execute("SELECT from_version_id, to_version_id, method, params_json FROM cross_mappings ORDER BY 1, 2")]
