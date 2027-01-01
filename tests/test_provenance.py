"""Where each measured score is from: in the database, the API and the pages."""
import csv
import json
import os
import shutil
import subprocess
import urllib.parse

import pytest

from benchgap.db import connect, init_db
from benchgap.ingest import ingest_csv
from test_web import WEB, get, get_json, php, server  # noqa: F401 (the fixture)

EPOCH = "https://epoch.ai/data/benchmark_data.zip"


@pytest.fixture(scope="module")
def gapfilled_db(build, tmp_path_factory):
    """The built database with one score taken over by a second source."""
    conn = connect(tmp_path_factory.mktemp("two") / "two.db")
    build["conn"].backup(conn)
    conn.execute("UPDATE scores SET data_source = 'epoch', source_url = ?, retrieved_at = '2027-01-02' WHERE id ="
                 " (SELECT MIN(id) FROM scores WHERE source = 'measured')", (EPOCH,))
    conn.commit()
    return conn


def test_every_score_names_its_source(server):  # noqa: F811
    scores = get_json(server, "/api/v1/scores.json")["scores"]
    assert all((s["provenance"] is None) == (s["source"] == "estimated") for s in scores)
    one, = [s for s in scores if (s["provenance"] or {}).get("source") == "epoch"]
    assert one["provenance"] == {"source": "epoch", "name": "Epoch AI", "url": EPOCH, "license": "CC BY 4.0",
                                 "license_url": "https://creativecommons.org/licenses/by/4.0/", "retrieved_at": "2027-01-02",
                                 "tier": "archived"}     # the tier is the score's own, not its source's
    frozen = next(s for s in scores if (s["provenance"] or {}).get("source") == "benchlm")
    assert frozen["provenance"]["license"] == "CC BY-NC 4.0" and frozen["provenance"]["retrieved_at"] == "2026-10-07"
    assert frozen["provenance"]["tier"] == "archived"
    found = get_json(server, f"/api/v1/search?model={one['model']}&benchmark={one['benchmark']}")
    assert found["provenance"] == one["provenance"]
    rows = list(csv.DictReader(get(server, "/api/v1/scores.csv")[1].splitlines()))
    assert list(rows[0])[:13][-1] == "inputs"     # v1's columns keep their places
    assert list(rows[0])[-1] == "tier"
    assert sum(r["data_source"] == "epoch" and r["license"] == "CC BY 4.0" for r in rows) == 1


def test_sources_are_credited(server):  # noqa: F811
    index = get_json(server, "/api/v1/")
    assert {s["id"] for s in index["data_sources"]} == {"benchlm", "epoch"}
    for page in ("/method", "/method.md"):
        body = get(server, page)[1]
        for text in ("Data from BenchLM.ai", "CC BY-NC 4.0", "frozen 2026-12-31", "Modified:", "Epoch AI", "CC BY 4.0"):
            assert text in body, (page, text)


def test_one_score_twice_in_a_file_is_an_error(tmp_path):
    conn = connect(tmp_path / "x.db")
    init_db(conn)
    head = "model_slug,model_name,benchmark,version,harness,score,data_source,source_url,retrieved_at\n"
    (tmp_path / "x.csv").write_text(head + "m,M,b,current,h,0.5,epoch,https://x.org,2027-01-01\nm,M,b,current,h,0.6,vals,https://x.org,2027-01-01\n")
    with pytest.raises(ValueError, match="two scores for m on b/current@h"):
        ingest_csv(conn, tmp_path / "x.csv")


@pytest.mark.parametrize("bad, why", [
    (["", "https://x.org", "2027-01-01", "0.5"], "data_source"), (["nobody", "https://x.org", "2027-01-01", "0.5"], "nobody"),
    (["epoch", "", "2027-01-01", "0.5"], "source_url"), (["epoch", "https://x.org", "", "0.5"], "retrieved_at"),
    (["epoch", "https://x.org", "2027-01-01", "57"], "57"), (["epoch", "https://x.org", "2027-01-01", "nan"], "nan"),
])
def test_scores_without_an_origin_or_a_fraction_are_refused(tmp_path, bad, why):
    conn = connect(tmp_path / "x.db")
    init_db(conn)
    source, url, at, score = bad
    (tmp_path / "x.csv").write_text("model_slug,model_name,benchmark,version,harness,data_source,source_url,retrieved_at,score\n"
                                    f"m,M,b,current,h,epoch,https://x.org,2027-01-01,0.5\nn,N,b,current,h,{source},{url},{at},{score}\n")
    with pytest.raises(ValueError, match=why):
        ingest_csv(conn, tmp_path / "x.csv")
    assert conn.execute("SELECT COUNT(*) FROM scores").fetchone()[0] == 0      # all of a file or nothing


def test_board_pages_name_their_sources(server):  # noqa: F811
    one, = [s for s in get_json(server, "/api/v1/scores.json")["scores"] if (s["provenance"] or {}).get("source") == "epoch"]
    board, = [b for b in get_json(server, "/api/v1/benchmarks.json")["benchmarks"] if b["key"] == one["benchmark"]]
    assert board["status"] == "archived"
    for suffix in ("", ".md"):
        body = get(server, urllib.parse.urlsplit(board["page"]).path + suffix)[1]
        for text in ("Epoch AI", "(CC BY 4.0)", "BenchLM.ai", "(CC BY-NC 4.0, frozen 2026-12-31)", "No longer updated"):
            assert text in body, (suffix, text)


@pytest.mark.parametrize("change", [
    "UPDATE scores SET data_source = NULL, tier = NULL",        # loaded before scores named their source
    "DROP TABLE data_sources", "ALTER TABLE scores DROP COLUMN tier"])
def test_older_databases_keep_their_credit(build, tmp_path, change):
    conn = connect(tmp_path / "old.db")
    build["conn"].backup(conn)
    conn.executescript(f"PRAGMA foreign_keys = OFF; {change}")
    conn.close()
    data = json.loads(php(f"$db = new PDO('sqlite:{tmp_path}/old.db'); $db->setAttribute(PDO::ATTR_DEFAULT_FETCH_MODE, PDO::FETCH_ASSOC);"
                          " echo json_encode(Benchgap\\Snapshot::build($db));"))
    assert {s["d"] for s in data["scores"] if s["s"] == "m"} == {"benchlm"}
    (source,) = data["meta"]["sources"]
    assert source["name"] == "BenchLM.ai" and source["license"] == "CC BY-NC 4.0" and source["tier"] == "archived"
    assert {b["status"] for b in data["benchmarks"]} == {"archived"}
    assert data["meta"]["counts"]["archived"] == data["meta"]["counts"]["measured"]


def test_live_boards_come_first():
    code = """$b = fn ($key, $n, $status, $featured = false) => ['id' => $key, 'key' => $key, 'label' => $key, 'capability' => 'math',
        'listed' => true, 'n_measured' => $n, 'status' => $status, 'featured' => $featured];
    $all = [$b('old', 90, 'archived'), $b('first', 5, 'archived', true), $b('few', 20, 'live'), $b('many', 30, 'live')];
    $default = $b(Benchgap\\Snapshot::DEFAULT_BENCH, 1, 'archived');
    $picker = new ReflectionMethod(Benchgap\\Snapshot::class, 'picker');
    echo json_encode([$picker->invoke(null, $all)['math'], Benchgap\\Snapshot::home([...$all, $default]),
        Benchgap\\Snapshot::home([...$all, ['status' => 'live'] + $default]), Benchgap\\Snapshot::home([$all[0], $default])]);"""
    default = "terminal-bench41/current"
    assert json.loads(php(code)) == [["many", "few", "first", "old"], "many", default, default]


def test_a_benchmark_of_both_kinds_of_models_joins_no_fields():
    """Twelve routing models of a decision board were run on a general board as well: on it they are still no
    general models, and the frontier is not theirs (ClaimBench and the Decision Index, January 2027)."""
    code = """$models = $scores = [];
    $bench = fn ($id) => ['id' => $id, 'listed' => true];
    foreach (range(1, 70) as $m) {
        $models[] = ['id' => $m, 'dense' => true];
        // 1-40 general (benchmarks 1-9), 41-70 routing models (11-16); 10 has 12 of these and 9 of those
        foreach ($m <= 40 ? range(1, 9) : range(11, 16) as $b) {
            $scores[] = ['m' => $m, 'b' => $b, 'v' => $m / 100, 's' => 'm'];
        }
        if ($m <= 9 || $m > 58) {
            $scores[] = ['m' => $m, 'b' => 10, 'v' => $m / 100, 's' => 'm'];
        }
    }
    echo json_encode(Benchgap\\Compare::compute(['benchmarks' => array_map($bench, range(1, 16)),
        'models' => $models, 'scores' => $scores]));"""
    compare = json.loads(php(code))
    assert sorted(g[0] for g in compare["general"]) == list(range(1, 41))
    assert [g[0] for g in compare["frontier"]] == [40, 39, 38, 37]


def test_a_partly_frozen_board_says_so(build, tmp_path):
    """A lower score that is updated does not make the top one newer."""
    conn = connect(tmp_path / "partly.db")
    build["conn"].backup(conn)
    version, n = conn.execute("SELECT version_id, COUNT(*) n FROM scores WHERE source = 'measured' GROUP BY version_id ORDER BY n DESC").fetchone()
    conn.execute("UPDATE scores SET tier = 'independent', retrieved_at = '2027-01-02' WHERE id = (SELECT id FROM scores"
                 " WHERE source = 'measured' AND version_id = ? ORDER BY value LIMIT 1)", (version,))
    conn.commit()
    conn.close()
    board, page = json.loads(php(f"$db = new PDO('sqlite:{tmp_path}/partly.db'); $db->setAttribute(PDO::ATTR_DEFAULT_FETCH_MODE, PDO::FETCH_ASSOC);"
                                 " $data = Benchgap\\Snapshot::build($db); $pages = new Benchgap\\Pages(new Benchgap\\Api($data));"
                                 f" $b = array_column($data['benchmarks'], null, 'id')[{version}];"
                                 " echo json_encode([$b, $pages->markdown($pages->board($b['key']), '/')]);"))
    assert (board["status"], board["n_archived"], board["retrieved_at"]) == ("live", n - 1, "2027-01-02")
    assert "As of 2026-10-07, the highest measured score" in page and f"{n - 1} of these {n} scores are no longer updated" in page


def test_the_data_branch_has_nothing_of_the_boards_kept_out_of_git(tmp_path):
    """scripts/data_branch.sh, from one run to the next."""
    def sh(*args, cwd=tmp_path / "repo", **env):
        return subprocess.run(args, cwd=cwd, env={**os.environ, **env}, check=True, capture_output=True, text=True).stdout

    who = {f"GIT_{x}_{y}": "t@example.org" for x in ("AUTHOR", "COMMITTER") for y in ("NAME", "EMAIL")}
    repo = tmp_path / "repo"
    for name in ("scripts/data_branch.sh", "scripts/public_history.py", "THIRD_PARTY_NOTICES.md", "src/benchgap/sources.json",
                 "src/benchgap/sources/baseline.json"):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(WEB.parent / name, repo / name)
    (repo / "data/sources").mkdir(parents=True)
    (repo / "data/sources/manifest.json").write_text("{}")
    carried = json.loads((repo / "src/benchgap/sources/baseline.json").read_text())["carried"]["benchmarks"]
    lines = [json.dumps({"pair_id": f"f:{pair}", "n": 9}) for pair in ("mmlu|gpqa", f"mmlu|{carried[0]}", f"{carried[1]}|gpqa", "a|b")]
    history = repo / "data/harness_tax_history.jsonl"
    history.write_text("".join(f"{line}\n" for line in lines))
    sh("git", "init", "--quiet", "--bare", str(tmp_path / "origin"), cwd=tmp_path)
    sh("git", "init", "--quiet")
    sh("git", "remote", "add", "origin", str(tmp_path / "origin"))

    assert "the first run" in sh("bash", "scripts/data_branch.sh", "restore")
    sh("bash", "scripts/data_branch.sh", "save", **who)
    assert sh("git", "show", "refs/heads/data:harness_tax_history.jsonl", cwd=tmp_path / "origin").splitlines() == [lines[0], lines[3]]
    sh("bash", "scripts/data_branch.sh", "restore")
    assert history.read_text().splitlines() == lines        # the cache's whole copy stays
    history.write_text(lines[0] + "\n")                     # it was lost: the public part is back
    sh("bash", "scripts/data_branch.sh", "restore")
    assert history.read_text().splitlines() == [lines[0], lines[3]]
    sh("bash", "scripts/data_branch.sh", "save", **who)
