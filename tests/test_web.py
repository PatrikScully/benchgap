"""Tests for the website backend (web/serve.php) on the test database.

They need PHP (with PDO SQLite, for the test database) and web/vendor (composer install in web/);
without them they are skipped.
"""
from __future__ import annotations

import json
import math
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import ROUND_HALF_UP, Decimal
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from benchgap import fit, gapfill, harness_tax, report
from benchgap.db import connect, get_or_create_model, get_or_create_version, init_db, set_measured_score
from benchgap.families import load_families, normalize_name
from benchgap.fitting import CANDIDATES
from benchgap.sources import adapters, publish, registry
from benchgap.sources.baseline import pins
from benchgap.sources.identity import PROVIDERS

WEB = Path(__file__).resolve().parent.parent / "web"
PHP = shutil.which("php")
pytestmark = pytest.mark.skipif(
    PHP is None or not (WEB / "vendor" / "autoload.php").exists(),
    reason="needs php and web/vendor (composer install in web/)",
)


def _php_round(x: float, places: int) -> float:
    """PHP's round(): a tie (as the shortest decimal shows it, e.g. 0.04375) goes away from zero,
    where Python's would follow the binary value below it."""
    return float(Decimal(repr(x)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


@pytest.fixture(scope="module")
def server(gapfilled_db, tmp_path_factory):
    """PHP's built-in server running serve.php on the test database.

    It runs from a copy of web/ whose config.php points at the test database.
    """
    db_path = gapfilled_db.execute("PRAGMA database_list").fetchone()[2]
    web = tmp_path_factory.mktemp("web") / "web"
    shutil.copytree(WEB, web, ignore=shutil.ignore_patterns("vendor", "config.php"))
    (web / "vendor").symlink_to(WEB / "vendor")
    (web / "config.php").write_text(f"<?php return ['dsn' => 'sqlite:{db_path}'];\n")
    # chunks as the bundled site has them (deploy.yml): shared code, and a page's own
    (web / "assets" / "chunks").mkdir()
    for chunk in ["chunk-SHARED.js", "board-PAGE.js"]:
        (web / "assets" / "chunks" / chunk).write_text("")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = subprocess.Popen(
        [PHP, "-S", f"127.0.0.1:{port}", "-t", str(web), str(web / "serve.php")],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            urllib.request.urlopen(url + "/")
            break
        except OSError:
            time.sleep(0.1)
    yield url
    proc.terminate()
    proc.wait()


def get(server, path):
    with urllib.request.urlopen(server + path) as r:
        return r.headers, r.read().decode()


def get_json(server, path):
    return json.loads(get(server, path)[1])


def php(code: str) -> str:
    """Run PHP code with the backend's classes loaded."""
    return subprocess.run(
        [PHP, "-r", f"require '{WEB}/vendor/autoload.php'; {code}"],
        capture_output=True, text=True, check=True,
    ).stdout


def test_front_end_modules_name_each_function_once():
    # a second declaration of a function inside another one silently replaces the first (they are
    # hoisted), which breaks whatever used the first; the front-end is app.js and its modules (js/)
    for path in [WEB / "assets" / "app.js", *(WEB / "assets" / "js").rglob("*.js")]:
        if "vendor" in path.parts:
            continue
        names = re.findall(r"^\s*function (\w+)\(", path.read_text(), re.M)
        assert not {n for n in names if names.count(n) > 1}, path


def test_front_end_modules_import_what_they_use():
    # a name of core.js used without its import stops the page that uses it, and only in a browser
    for path in (WEB / "assets" / "js" / "pages").glob("*.js"):
        text = path.read_text()
        imported = {n.strip() for names in re.findall(r"^import \{(.*?)\} from", text, re.M | re.S) for n in names.split(",")}
        for name in ("D", "ix"):
            assert not re.search(rf"(?<![\w$.]){name}\.\w", text) or name in imported, (path, name)


def test_backend_sql_runs_on_mysql():
    # the tests run the backend on SQLite, benchgap.net on MySQL: SQL that only SQLite knows
    # passes here and breaks every page there (COLLATE NOCASE did)
    sqlite_only = re.compile(r"COLLATE\s+NOCASE", re.I)
    for path in [WEB / "serve.php", *(WEB / "src").glob("*.php")]:
        assert not sqlite_only.search(path.read_text()), path


def test_reliability_tiers():
    cases = php(
        "foreach ([[0.03, 0.9, 20, false], [0.07, 0.9, 20, false], [0.12, 0.9, 20, false],"
        " [0.03, 0.9, 20, true], [0.03, 0.9, 6, true], [0.03, 0.4, 20, false],"
        " [0.12, 0.2, 5, true], [null, 0.9, 20, false]] as $c)"
        " echo json_encode(Benchgap\\Snapshot::reliability(...$c)), \"\\n\";"
    ).splitlines()
    tiers = [json.loads(c)[0] for c in cases]
    # each warning demotes one tier; low is the floor; no error estimate is low
    assert tiers == ["high", "medium", "low", "medium", "low", "medium", "low", "low"]
    assert json.loads(cases[0])[1] == [] and len(json.loads(cases[6])[1]) == 4


def test_the_validation_uses_the_sites_levels():
    """scripts/holdout_eval.py groups the estimates by confidence as the site does."""
    sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
    from holdout_eval import level
    cases = [(loo, r2, n, far) for loo in (0.03, 0.07, 0.12) for r2 in (0.4, 0.9) for n in (6, 20)
             for far in (False, True)]
    got = json.loads(php(f"echo json_encode(array_map(fn ($c) => Benchgap\\Snapshot::reliability(...$c)[0], json_decode('{json.dumps(cases)}')));"))
    assert got == [level({"loo": loo, "r2": r2, "n": n, "extrapolated": far}) for loo, r2, n, far in cases]


def test_estimates_show_the_error_of_the_best_calibration(server):
    """The ± is the leave-one-out error of the calibration that made the estimate, and sets its level."""
    data, checked = get_json(server, "/data/benchgap.json"), set()
    gate, mappings = data["meta"]["confidence_levels"], {m["id"]: m for m in data["mappings"]}
    for s in data["scores"]:
        if s["s"] != "e" or s["via"]["kind"] != "uni":
            continue
        m = mappings[s["via"]["mapping"]]
        assert (s["b"], s["via"]["from"][0]["b"], s["method"]) == (m["to"], m["from"], m["method"])
        assert s["sd"] == m["loo"]
        lo, hi = m["range"]
        x = s["via"]["from"][0]["v"]
        assert lo - (hi - lo) - 1e-3 <= x <= hi + (hi - lo) + 1e-3
        if not s["why"]:
            level = "high" if m["loo"] * 100 <= gate["high_max_pp"] else "medium" if m["loo"] * 100 <= gate["medium_max_pp"] else "low"
            assert s["tier"] == level
            checked.add(level)
    assert checked


def test_runs_of_one_benchmark_are_one_entry():
    """Runs::of(): only listed runs, only if there are two; the button opens the one still updated, then the most measured."""
    code = """$b = fn ($id, $name, $n, $status, $listed = true) => ['id' => $id, 'key' => "$name/current", 'n_measured' => $n, 'status' => $status, 'listed' => $listed];
    echo json_encode(Benchgap\\Runs::of([$b(1, 'gpqa-diamond', 97, 'reported'), $b(2, 'vals-gpqa-diamond', 187, 'archived'), $b(3, 'epoch-gpqa-diamond', 50, 'live'),
        $b(4, 'aa-gpqa-diamond', 300, 'live', false), $b(5, 'hle', 10, 'archived'), $b(6, 'aa-hle', 20, 'archived'),
        $b(7, 'scicode', 9, 'live'), $b(8, 'aa-sci-code', 9, 'live', false), $b(9, 'programbench', 9, 'live'), $b(10, 'vals-programbench', 9, 'live')]));"""
    groups = {g["label"]: g for g in json.loads(php(code))}
    assert {k: g["lead"] for k, g in groups.items()} == {"GPQA Diamond": 3, "HLE": 6}
    assert [(r["id"], r["by"]) for r in groups["GPQA Diamond"]["runs"]] == [(1, "Published"), (3, "Epoch AI"), (2, "Vals AI")]


def test_picker_has_the_lead_of_several_runs_only():
    code = """$b = fn ($id, $name, $n) => ['id' => $id, 'key' => "$name/current", 'label' => $name, 'n_measured' => $n, 'status' => 'archived', 'listed' => true, 'featured' => false, 'capability' => 'knowledge'];
    $all = [$b(1, 'hle', 10), $b(2, 'aa-hle', 20), $b(3, 'gpqa', 15)];
    echo json_encode((new ReflectionMethod(Benchgap\\Snapshot::class, 'picker'))->invoke(null, $all, Benchgap\\Runs::of($all)));"""
    assert json.loads(php(code)) == {"knowledge": [2, 3]}


def test_runs_agree_with_the_harness_tax():
    """What the harness tax pairs as one benchmark in several harnesses is one button, and no run is in two."""
    groups = json.loads(php("echo json_encode(Benchgap\\Runs::GROUPS);"))
    names = [n for runs in groups.values() for n in runs]
    assert len(names) == len(set(names))
    of = {n: label for label, runs in groups.items() for n in runs}
    other_questions = {"livecodebench-v6", "livecodebench-pro"}
    for f in load_families():
        if len({v["harness"] for v in f["versions"]}) > 1:
            assert len({of.get(v["name"]) for v in f["versions"] if v["name"] not in other_questions} | {None}) == 2, f["family_id"]


def test_harness_tax_leaves_out_pairs_with_few_models(tmp_path):
    """Nor their differences, nor a family that has no other pair."""
    conn = connect(tmp_path / "tax.db")
    init_db(conn)
    families = []
    for name, sizes in {"enough": (5, 5, 4), "few": (4, 4)}.items():
        versions = [{"name": f"{name}-{i}", "harness": f"h{i}"} for i in range(len(sizes))]
        for v, n in zip(versions, sizes):
            version = get_or_create_version(conn, v["name"], "current", v["harness"])
            for m in range(n):
                set_measured_score(conn, get_or_create_model(conn, f"m{m}", f"M {m}"), version, 0.1 * m, "2027-01-01")
        families.append({"family_id": name, "label": name, "capability": "coding", "tier": None, "same_item_set": "verified",
                         "status": "active", "versions": versions})
    harness_tax.store(conn, harness_tax.analyze(conn, families))
    conn.commit()
    assert [tuple(r) for r in conn.execute("SELECT n_models, low_overlap FROM harness_tax_pairs ORDER BY id")] == [(5, 0), (4, 1), (4, 1), (4, 1)]
    tax = json.loads(php(f"$db = new PDO('sqlite:{tmp_path}/tax.db'); $db->setAttribute(PDO::ATTR_DEFAULT_FETCH_MODE, PDO::FETCH_ASSOC);"
                         " echo json_encode((new ReflectionMethod(Benchgap\\Snapshot::class, 'harnessTax'))->invoke(null, $db, []));"))
    assert [(p["family_id"], p["n"], p["low_overlap"]) for p in tax["pairs"]] == [("enough", 5, False)]
    assert [f["family_id"] for f in tax["families"]] == ["enough"] and len(tax["families"][0]["versions"]) == 2
    assert list(tax["deltas"]) == [str(tax["pairs"][0]["id"])] and len(tax["deltas"][str(tax["pairs"][0]["id"])]) == 5


def test_runs_know_every_board_of_the_sources():
    """A board that a source brings, and that the site has under a like name too, is in a group or left out on purpose."""
    groups = json.loads(php("echo json_encode(Benchgap\\Runs::GROUPS);"))
    grouped = {n for runs in groups.values() for n in runs}
    # (some have their source's name before the benchmark's: openrouter-gpqa-diamond)
    ours = {b: normalize_name(b.removeprefix(f"{sid}-")) for sid, a in adapters().items() for b in a.BOARDS}
    names = {b: normalize_name(b) for b in pins()["order"]} | ours
    assert grouped <= names.keys(), "a run of no benchmark"
    like = Counter(names.values())
    alone = {b for b in ours.keys() - grouped if like[names[b]] > 1}
    assert alone == {"extractbench"}        # (Pro is another test, on other documents)


def test_provider():
    names = ["Claude Opus 5.5 (max with fallback)", "GPT-6 Astra (high)", "o3", "Gemini 3 Flash", "Inkling (xhigh)"]
    out = php(f"foreach ({json.dumps(names)} as $n) echo Benchgap\\Snapshot::provider($n), ' ';")
    assert out.split() == ["anthropic", "openai", "openai", "google", "other"]


def test_settings_match_the_method():
    meta = json.loads(php(
        "echo json_encode(['gate' => Benchgap\\Snapshot::QUALITY_GATE, 'reach' => Benchgap\\Snapshot::REACH, 'dense' => Benchgap\\Snapshot::DENSE,"
        " 'caps' => array_keys(Benchgap\\Snapshot::CAPABILITY_LABELS), 'curves' => array_keys(Benchgap\\Curves::EQUATIONS),"
        " 'listed' => Benchgap\\Snapshot::LISTED,"
        " 'providers' => (new ReflectionClassConstant('Benchgap\\Snapshot', 'PROVIDERS'))->getValue()]);"
    ))
    assert meta["gate"] == {"min_pairs": fit.MIN_PAIRS, "min_r2": fit.MIN_R2, "max_loo_pp": pytest.approx(fit.MAX_LOO_RMSE * 100)}
    assert meta["reach"] == gapfill.REACH
    assert meta["dense"] == {"min_models": report.DEFAULT_MIN_MODELS, "min_benchmarks": report.DEFAULT_MIN_BENCHMARKS}
    assert meta["caps"] == report.CAPABILITY_ORDER
    assert meta["curves"] == list(CANDIDATES)
    first = json.loads(php("echo json_encode((new ReflectionClassConstant('Benchgap\\Snapshot', 'FIRST_SOURCE'))->getValue());"))
    for k in ("id", "name", "url", "license", "license_url", "attribution", "changes", "tier"):
        assert first[k] == registry()["benchlm"][k], k
    rule = f"at least one estimate, at least {publish.MIN_LISTED} models, and at least {publish.MIN_MEASURED} of them and {publish.MIN_MEASURED_PCT}% measured"
    assert (WEB / "api/v1/openapi.json").read_text(encoding="utf-8").count(rule) == 2
    assert meta["listed"] == {"min_estimated": publish.MIN_ESTIMATED, "min_models": publish.MIN_LISTED,
                              "min_measured": publish.MIN_MEASURED, "min_measured_pct": publish.MIN_MEASURED_PCT}
    assert [(pattern.strip("/"), p) for pattern, (p, _) in meta["providers"].items()] == PROVIDERS


def test_curves_match_python():
    """Curves.php plots and prints the same curves as fitting.py."""
    from benchgap.fitting import predict

    params = {
        "linear": {"slope": 0.8, "intercept": -0.05},
        "mm": {"vmax": 1.2, "k": 0.3},
        "mm_offset": {"y0": 0.1, "vmax": 0.9, "k": 0.4},
        "mm_offset_inv": {"y0": 0.05, "vmax": 0.8, "k": 0.6},
        "hill": {"y0": 0.02, "a": 0.95, "k": 0.4, "n": 2.5},
        "logistic": {"y0": 0.05, "a": 0.9, "k": 12.0, "xmid": 0.5},
    }
    xs = [i / 20 for i in range(21)]
    got = json.loads(php(
        f"$params = json_decode('{json.dumps(params)}', true); $out = [];"
        " foreach ($params as $m => $p) $out[$m] = ["
        f"  array_map(fn ($x) => Benchgap\\Curves::predict($m, $p, $x), {json.dumps(xs)}),"
        "  Benchgap\\Curves::equation($m, $p)];"
        " echo json_encode($out, JSON_UNESCAPED_UNICODE);"
    ))
    for method, p in params.items():
        ys, equation = got[method]
        assert ys == pytest.approx(predict(method, p, xs).tolist(), abs=1e-12), method
        assert equation == CANDIDATES[method].equation.format(**p), method


def test_site_data_matches_database(server, gapfilled_db, writable_db):
    headers, body = get(server, "/data/benchgap.json")
    assert headers["Content-Type"].startswith("application/json")
    data = json.loads(body)
    c = data["meta"]["counts"]
    # the site lists the benchmarks with an estimate, enough models and enough of them measured; its counts are of those
    listed = {b["id"] for b in data["benchmarks"] if b["listed"]}
    assert listed and listed == {
        b["id"] for b in data["benchmarks"] if b["n_estimated"] >= 1 and b["n_measured"] + b["n_estimated"] >= 10
        and b["n_measured"] >= 8 and b["n_measured"] / (b["n_measured"] + b["n_estimated"]) >= 0.1
    }
    # and the daily job counts the same ones
    assert listed == {r[0] for r in gapfilled_db.execute(publish.LISTED)}
    assert c["benchmarks"] == len(listed)
    marks = ",".join("?" * len(listed))
    count = lambda source: gapfilled_db.execute(
        f"SELECT COUNT(*) FROM scores WHERE source = ? AND version_id IN ({marks})", (source, *listed)
    ).fetchone()[0]
    assert c["measured"] == count("measured")
    assert c["estimated"] == count("gapfilled") == sum(c["confidence"].values()) > 0
    assert c["confidence"]["high"] > 0 and c["confidence"]["low"] > 0
    # the dense core is the display filter's, over the listed benchmarks' scores
    writable_db.execute(f"DELETE FROM scores WHERE version_id NOT IN ({marks})", tuple(listed))
    dense_versions, dense_models = report.display_filter(writable_db)
    assert {b["id"] for b in data["benchmarks"] if b["dense"]} == dense_versions
    assert {m["id"] for m in data["models"] if m["dense"]} == dense_models
    best = {m["id"] for m in report.best_mappings(gapfilled_db)}
    assert {m["id"] for m in data["mappings"]} == best
    for m in data["mappings"]:
        assert len(m["curve"]) >= 51 and m["equation"].startswith("y = ")


def test_page_data_slices_the_site_data(server):
    """Each page's data (data/..., Site.php) is its slice of the whole site data, in the order
    the page shows it (orders that do not depend on the visitor are made on the server)."""
    whole = get_json(server, "/data/benchgap.json")
    site = get_json(server, "/data/site.json")
    for k in ("capabilities", "benchmarks", "models"):
        assert site[k] == whole[k]
    assert [m["name"].lower() for m in whole["models"]] == sorted(m["name"].lower() for m in whole["models"])
    listed = {b["id"] for b in whole["benchmarks"] if b["listed"]}
    highest_first = lambda scores: sorted(scores, key=lambda s: -s["v"])  # noqa: E731 (stable: ties keep their order)

    # the leaderboard picker: each capability's listed benchmarks, the featured ones first (in the
    # site's order), then the most measured; of the runs of one benchmark only the lead
    merged = {r["id"] for g in site["runs"] for r in g["runs"]} - {g["lead"] for g in site["runs"]}
    for cap, ids in site["picker"].items():
        benches = [b for b in whole["benchmarks"] if b["listed"] and b["capability"] == cap and b["id"] not in merged]
        rest = sorted((b for b in benches if not b["featured"]), key=lambda b: (-b["n_measured"], b["label"].lower()))
        assert ids == [b["id"] for b in benches if b["featured"]] + [b["id"] for b in rest]
    assert sum(map(len, site["picker"].values())) == len(listed) - len(merged)
    home = site["meta"]["home"]
    assert home in {b["key"] for b in whole["benchmarks"] if b["listed"]}
    scores = whole["scores"]

    bench = next(b for b in whole["benchmarks"] if b["key"] == home)
    board = get_json(server, f"/data/b/{home}.json")
    assert board == {"benchmark": bench["id"], "scores": highest_first(s for s in scores if s["b"] == bench["id"])}
    assert get_json(server, "/data/home.json") == board
    model = whole["models"][0]
    assert get_json(server, f"/data/model/{model['slug']}.json")["scores"] == [
        s for s in scores if s["m"] == model["id"] and s["b"] in listed
    ]

    kinds = {"high": 1, "medium": 2, "low": 3}
    matrix = get_json(server, "/data/matrix.json")
    cells = matrix["cells"]
    assert cells == [[s["m"], s["b"], _php_round(s["v"], 4), 0 if s["s"] == "m" else kinds[s["tier"]]] for s in scores if s["b"] in listed]
    # each column's measured range, and the rows most measured first
    for b in listed:
        vals = [c[2] for c in cells if c[1] == b and c[3] == 0]
        assert matrix["range"].get(str(b)) == ([min(vals), max(vals)] if vals else None)
    rows = sorted((m for m in whole["models"] if m["listed"]), key=lambda m: -m["n_measured"])  # ties: by name, as whole
    assert matrix["models"] == [m["id"] for m in rows]
    est = next(s for s in scores if s["s"] == "e")
    assert get_json(server, f"/data/score/{est['m']}/{est['b']}.json") == est

    maps = get_json(server, "/data/calibration.json")["mappings"]
    # the best first
    assert [m["id"] for m in maps] == [m["id"] for m in sorted(
        (m for m in whole["mappings"] if m["from"] in listed and m["to"] in listed), key=lambda m: m["loo"])]
    assert "points" not in maps[0] and "curve" not in maps[0]
    # by its pair of benchmarks' keys: the ids change with every rebuild
    key = {b["id"]: b["key"] for b in whole["benchmarks"]}
    one = get_json(server, f"/data/calibration/{key[maps[0]['from']]}/to/{key[maps[0]['to']]}.json")
    assert one["mapping"] == next(m for m in whole["mappings"] if m["id"] == maps[0]["id"])
    assert one["estimates"] == highest_first(s for s in scores if s["s"] == "e" and s["via"]["kind"] == "uni" and s["via"]["mapping"] == maps[0]["id"])
    assert len(one["estimates"]) == maps[0]["n_used"]

    # the cross-domain fits: compact, between listed benchmarks
    cross_doc = get_json(server, "/data/cross.json")
    cross = cross_doc["cross"]
    assert cross and cross == [c for c in whole["cross_mappings"] if c[0] in listed and c[1] in listed]
    # ... summed up by capability pair: the median and the best of those that pass the gate
    cap = {b["id"]: b["capability"] for b in whole["benchmarks"]}
    by_caps = {}
    for c in cross:
        by_caps.setdefault(f"{cap[c[0]]}:{cap[c[1]]}", []).append(c)
    assert set(cross_doc["summary"]) == set(by_caps)
    for caps, rows in by_caps.items():
        ok = sorted(([c[0], c[1], c[5]] for c in rows if c[6] and c[5] is not None), key=lambda c: c[2])
        assert cross_doc["summary"][caps] == {
            "n": len(rows), "n_pass": len(ok), "median": ok[len(ok) // 2][2] if ok else None, "best": ok[0] if ok else None}
    assert whole["meta"]["counts"]["cross_mappings"] == len(whole["cross_mappings"])

    # the multivariate view's fits: of listed benchmarks from listed ones, each model's prediction
    multi = get_json(server, "/data/multivariate.json")["multivariate"]
    assert multi and multi == [m for m in whole["cross_multi_mappings"] if m["to"] in listed and set(m["from"]) <= listed]
    assert all(len(m["from"]) >= 2 and len(m["points"]) == m["n"] for m in multi)
    assert whole["meta"]["counts"]["cross_multi_mappings"] == len(whole["cross_multi_mappings"])

    # the API page's picker lists: the calibrations (as calibration.json, best first) and the harness-tax families
    api = get_json(server, "/data/api.json")
    assert api["mappings"] == [{k: m[k] for k in ("id", "from", "to", "loo")} for m in maps]
    assert api["families"] == [{k: f[k] for k in ("family_id", "label", "capability")} for f in whole["harness_tax"]["families"]]

    # the harness-tax pairs, the biggest disagreement first (no mean: last)
    means = [-1.0 if p["mean_abs_pp"] is None else p["mean_abs_pp"] for p in whole["harness_tax"]["pairs"]]
    assert means == sorted(means, reverse=True)

    # the compare view: every model's general performance - the share of benchmark duels it is
    # expected to win against every other model with a standing, from a Bradley-Terry fit over the
    # duels on the listed benchmarks (every two models with a score there, measured or estimated;
    # a tie is half a win each) - and the benchmarks it stands on measured, and the frontier, the
    # strongest tenth of dense models. A model measured mostly off the main field (the largest set of
    # benchmarks linked by 5+ dense models measured on both, and half of the smaller one's) has none,
    # as has one measured on no listed benchmark and estimated mostly off it
    by_bench, on, scored = {}, {}, {}
    for s in scores:
        if s["b"] not in listed:
            continue
        by_bench.setdefault(s["b"], {})[s["m"]] = s["v"]
        scored.setdefault(s["m"], set()).add(s["b"])
        if s["s"] == "m":
            on.setdefault(s["m"], []).append(s["b"])
    dense = {m["id"] for m in whole["models"] if m["dense"]}
    on_dense = {m: set(bs) for m, bs in on.items() if m in dense}
    links = {}
    for bs in on_dense.values():
        for x in bs:
            for y in bs - {x}:
                links.setdefault(x, {}).setdefault(y, 0)
                links[x][y] += 1
    every = set().union(*on_dense.values())
    size = {b: sum(b in bs for bs in on_dense.values()) for b in every}
    main, seen = set(), set()
    for b in sorted(every):
        if b in seen:
            continue
        field, stack = set(), [b]
        while stack:
            x = stack.pop()
            if x not in field:
                field.add(x)
                stack += [y for y, n in links.get(x, {}).items() if n >= 5 and n >= min(size[x], size[y]) / 2]
        seen |= field
        main = max(main, field, key=len)
    off_field = every - main
    standing = sorted(m for m in scored if 2 * len(set(on.get(m) or scored[m]) & off_field) <= len(on.get(m) or scored[m]))
    at = {m: i for i, m in enumerate(standing)}
    wins = np.zeros((len(standing), len(standing)))   # [i, j]: the duels i won against j
    for field in by_bench.values():
        ms = [m for m in field if m in at]
        idx, v = np.array([at[m] for m in ms]), np.array([field[m] for m in ms])
        wins[np.ix_(idx, idx)] += (v[:, None] > v[None, :]) + 0.5 * (v[:, None] == v[None, :])
    np.fill_diagonal(wins, 0)
    met, p = wins + wins.T, np.ones(len(standing))
    for _ in range(5000):   # the MM iteration, with one virtual tied duel against strength 1
        nxt = (wins.sum(1) + 0.5) / ((met / (p[:, None] + p[None, :])).sum(1) + 1 / (p + 1))
        nxt /= np.exp(np.log(nxt).mean())
        done = np.abs(np.log(nxt / p)).max() < 1e-8
        p = nxt
        if done:
            break
    share = (p[:, None] / (p[:, None] + p[None, :])).sum(1) - 0.5   # less the duel against itself
    expected = {m: (share[i] / (len(standing) - 1), len(scored[m]), sorted(on.get(m, []))) for m, i in at.items()}
    compare = get_json(server, "/data/compare.json")["compare"]
    general = compare["general"]
    assert sorted(g[0] for g in general) == standing
    for m, g, n, measured in general:
        assert abs(g - expected[m][0]) <= 1e-4 and (n, measured) == expected[m][1:]
    assert general == sorted(general, key=lambda r: (-r[1], -r[2], r[0]))
    ranked_dense = [g for g in general if g[0] in dense]
    assert compare["frontier"] == ranked_dense[: max(1, math.ceil(len(ranked_dense) / 10))]

    for path in ["/data/b/no-such/bench.json", "/data/model/no-such-model.json", "/data/calibration/999999.json", "/data/calibration/no-such/bench/to/no-such/other.json", "/data/score/0/0.json"]:
        with pytest.raises(urllib.error.HTTPError) as err:
            get(server, path)
        assert err.value.code == 404 and err.value.headers["Content-Type"].startswith("application/json")


def test_benchmark_descriptions(server):
    """What a benchmark is about (the seed's description): in the site data, the API, under the
    leaderboard's heading and in llms-full.txt; none for a benchmark without one."""
    site = {b["key"]: b for b in get_json(server, "/data/site.json")["benchmarks"]}
    key = "aa-terminal-bench21/current"
    about = site[key]["description"]
    assert about.startswith("Terminal-Bench 2.1 results") and site["critpt/current"]["description"] is None
    assert get_json(server, f"/api/v1/benchmarks/{key}.json")["benchmark"]["description"] == about
    # (escaped as Pages::esc does: htmlspecialchars with ENT_QUOTES)
    esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#039;")  # noqa: E731
    assert f'<p class="board-about">{esc(about)}</p>' in get(server, f"/b/{key}")[1]
    home = site[get_json(server, "/data/site.json")["meta"]["home"]]
    assert f'<p class="board-about">{esc(home["description"])}</p>' in get(server, "/")[1]
    assert f"\n## {site[key]['label']}\n\n{about}\n\n" in get(server, "/llms-full.txt")[1]


def test_api(server):
    index = get_json(server, "/api/v1/")
    assert index["api_version"] == "v1"
    benchmarks = get_json(server, "/api/v1/benchmarks.json")["benchmarks"]
    one = get_json(server, f"/api/v1/benchmarks/{benchmarks[0]['key']}.json")
    assert one["benchmark"]["key"] == benchmarks[0]["key"]
    assert [s["score"] for s in one["scores"]] == sorted((s["score"] for s in one["scores"]), reverse=True)
    model = get_json(server, "/api/v1/models.json")["models"][0]
    assert get_json(server, f"/api/v1/models/{model['slug']}.json")["model"] == model
    mapping = get_json(server, "/api/v1/mappings.json")["mappings"][0]
    detail = get_json(server, f"/api/v1/mappings/{mapping['id']}.json")
    assert detail["mapping"]["points"] and detail["mapping"]["curve"]
    headers, csv_text = get(server, "/api/v1/scores.csv")
    assert headers["Content-Type"].startswith("text/csv")
    # the CSV has every score the JSON has
    assert len(csv_text.strip().splitlines()) == len(get_json(server, "/api/v1/scores.json")["scores"]) + 1
    for path in ["/api/v1/models/no-such-model.json", "/api/v1/mappings/999999.json", "/api/v1/nope"]:
        with pytest.raises(urllib.error.HTTPError) as err:
            get(server, path)
        assert err.value.code == 404 and err.value.headers["Content-Type"].startswith("application/json")


def test_api_is_described_everywhere(server):
    """The endpoints are the same in index.json, openapi.json and the API page (js/pages/api.js API_ENDPOINTS),
    and every object has exactly the fields its openapi schema describes."""
    spec = json.loads((WEB / "api" / "v1" / "openapi.json").read_text())
    paths = {p.lstrip("/") for p in spec["paths"]}
    assert set(get_json(server, "/api/v1/")["endpoints"].values()) | {"index.json"} == paths
    page = re.search(r"const API_ENDPOINTS = \[(.*?)\n\];", (WEB / "assets" / "js" / "pages" / "api.js").read_text(), re.S).group(1)
    assert set(re.findall(r'^  \["([^"]+)"', page, re.M)) == paths

    schemas = spec["components"]["schemas"]

    def fields(name):
        schema = schemas[name]
        out = set(schema.get("properties", {}))
        for part in schema.get("allOf", []):
            out |= fields(part["$ref"].rsplit("/", 1)[1]) if "$ref" in part else set(part.get("properties", {}))
        return out

    benchmark = get_json(server, "/api/v1/benchmarks.json")["benchmarks"][0]
    assert set(benchmark) == fields("Benchmark")
    assert set(get_json(server, "/api/v1/models.json")["models"][0]) == fields("Model")
    scores = get_json(server, "/api/v1/scores.json")["scores"]
    assert all(set(s) == fields("Score") for s in scores)
    assert all(set(s["estimate"]) == fields("Estimate") for s in scores if s["estimate"])
    mapping = get_json(server, "/api/v1/mappings.json")["mappings"][0]
    assert set(mapping) == fields("Mapping")
    assert set(get_json(server, f"/api/v1/mappings/{mapping['id']}.json")["mapping"]) == fields("MappingDetail")
    assert set(get_json(server, "/api/v1/index.json")) == fields("About") | fields("Index")
    # the search's documents, each of its kind
    # (a search's note: only for a typo read as a name)
    model, bench = _listed(server, "models")[0], _listed(server, "benchmarks")[0]
    one = next(s for s in get_json(server, "/api/v1/scores.json")["scores"] if s["model"] == model["slug"])
    assert set(_search(server, model=one["model"], benchmark=one["benchmark"])[1]) == fields("SearchScore") - {"note"}
    assert set(_search(server, model=model["slug"])[1]) == fields("SearchModelScores") - {"note"}
    assert set(_search(server, benchmark=bench["key"])[1]) == fields("SearchLeaderboard") - {"note"}
    assert set(get_json(server, "/api/v1/")["search"]) == fields("SearchUsage")
    assert set(_search(server, model="")[1]) == fields("SearchHelp")
    hidden = next(m for m in get_json(server, "/data/benchgap.json")["models"] if not m["listed"])
    for doc in (_search(server, model="zzqqx")[1], _search(server, model=model["name"][:1])[1], _search(server, model=hidden["slug"])[1]):
        assert set(doc) <= fields("SearchMiss")


def test_revalidation(server):
    headers, _ = get(server, "/api/v1/models.json")
    assert headers["Access-Control-Allow-Origin"] == "*"
    request = urllib.request.Request(server + "/api/v1/models.json", headers={"If-None-Match": headers["ETag"]})
    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(request)
    assert err.value.code == 304


def test_pages_and_sitemap(server):
    # every page of the site is index.html at its own path, with its own head and content
    model = get_json(server, "/api/v1/models.json")["models"][0]
    mappings = get_json(server, "/api/v1/mappings.json")["mappings"]
    mapping = next(m for m in mappings if m["n_estimates"] > 0)
    unused = next((m for m in mappings if m["n_estimates"] == 0), None)   # (the test data's listed ones all make estimates)
    pages = {
        "/": "LLM Benchmark Leaderboard with Estimated Scores",
        "/matrix": "LLM benchmark score matrix",
        "/compare": "Compare two LLM models",
        "/method": "How missing benchmark scores are estimated",
        "/api": "Public API",
        "/calibration": "LLM benchmark calibrations",
        "/multivariate": "Multivariate LLM benchmark predictions",
        "/harness-tax": "The harness tax: how much harnesses disagree",
        "/publications": "Publications: the research behind benchgap",
        urllib.parse.urlsplit(mapping["page"]).path: "calibration",
        "/b/aa-terminal-bench21/current": "AA Terminal-Bench 2.1 leaderboard",
        f"/model/{model['slug']}": f"{model['name']} benchmark scores",
    }
    for path, title in pages.items():
        headers, body = get(server, path)
        assert headers["Content-Type"].startswith("text/html") and '<main id="main"' in body, path
        assert re.search(rf"<title>[^<]*{re.escape(title)} · benchgap</title>", body), path
        assert f'<link rel="canonical" href="https://benchgap.net{path}">' in body, path
        assert '<main id="main" class="wrap" tabindex="-1"><div class="page">' in body, path
        # and each is Markdown too, at its path with .md appended
        md_path = "/index.md" if path == "/" else f"{path}.md"
        assert f'<link rel="alternate" type="text/markdown" href="https://benchgap.net{md_path}">' in body, path
        headers, md = get(server, md_path)
        assert headers["Content-Type"].startswith("text/markdown") and md.startswith("# "), path
        assert not re.search(r"<(p|div|table|a|section)\b", md), path
        # the data app.js renders the page from loads alongside app.js; app.js and style.css by their content
        data = re.findall(r'<link rel="preload" href="(/data/[^"]+)" as="fetch"', body)
        assert data[0] == "/data/site.json" and len(data) == (1 if path in ("/method", "/publications") else 2), path
        assert all(get_json(server, url) for url in data), path
        assert re.search(r'<script type="module" src="/assets/app\.js\?v=[0-9a-f]+">', body), path
        # on the bundled site, the shared chunks and the page's own load alongside app.js
        chunks = re.findall(r'<link rel="modulepreload" href="/assets/chunks/([^"]+)">', body)
        assert chunks == ["chunk-SHARED.js", *(["board-PAGE.js"] if path == "/" or path.startswith("/b/") else [])], path
        assert re.search(r'<link rel="stylesheet" href="/assets/style\.css\?v=[0-9a-f]+">', body), path
    _, board = get(server, "/b/aa-terminal-bench21/current")
    assert "the highest measured score on AA Terminal-Bench 2.1 is" in board and f'href="/model/{model["slug"]}"' in get(server, "/matrix")[1]
    assert model["page"] == f"https://benchgap.net/model/{model['slug']}"
    # the compare pages: a pair, and one model with the frontier model to hold it against picked for it
    # (Compare::pick): the closest of the frontier models sharing at least 2/3 of the most measured
    # benchmarks any shares with it; the strongest for one with no standing
    compare = get_json(server, "/data/compare.json")["compare"]
    site = get_json(server, "/data/site.json")
    by_id = {m["id"]: m for m in site["models"]}
    by_slug = {m["slug"]: m for m in site["models"]}
    standing = {r[0]: r for r in compare["general"]}

    def pick(slug, provider=None):
        a = by_slug[slug]["id"]
        others = [f for f in compare["frontier"] if f[0] != a]
        pool = [f for f in others if by_id[f[0]]["provider"] == provider] or others
        if a not in standing:
            return by_id[pool[0][0]]
        shared = [len(set(standing[a][3]) & set(f[3])) for f in pool]
        pool = [f for f, n in zip(pool, shared) if n >= 2 / 3 * max(shared)]
        return by_id[min(pool, key=lambda f: abs(f[1] - standing[a][1]))[0]]

    assert compare["frontier"]
    below = next(r for r in reversed(compare["general"]) if r[0] not in {f[0] for f in compare["frontier"]})
    for slug in (model["slug"], by_id[compare["frontier"][0][0]]["slug"], by_id[below[0]]["slug"]):
        _, auto = get(server, f"/compare/{slug}")
        assert f"<title>{by_slug[slug]['name']} vs {pick(slug)['name']} benchmark scores · benchgap</title>" in auto
        assert "is the frontier model" in auto or "is the strongest frontier model" in auto
    pair_model = get_json(server, "/api/v1/models.json")["models"][1]
    _, pair = get(server, f"/compare/{model['slug']}/{pair_model['slug']}")
    assert f"<title>{model['name']} vs {pair_model['name']} benchmark scores · benchgap</title>" in pair
    assert '<meta name="robots" content="noindex">' in pair and "expected to win against every" in pair
    assert '<link rel="canonical" href="https://benchgap.net/compare">' in get(server, "/compare")[1]
    # or the model just below it (Compare::below): of the dense models with a standing, the first
    # ranked below it; none below, the closest above; with no standing, the strongest
    rank = {r[0]: i for i, r in enumerate(compare["general"])}

    def just_below(slug, provider=None):
        a = by_slug[slug]["id"]
        others = [r for r in compare["general"] if by_id[r[0]]["dense"] and r[0] != a]
        pool = [r for r in others if by_id[r[0]]["provider"] == provider] or others
        if a not in rank:
            return by_id[pool[0][0]]
        return by_id[next((r for r in pool if rank[r[0]] > rank[a]), pool[-1])[0]]

    top = by_id[compare["general"][0][0]]["slug"]
    for slug, provider in ((model["slug"], None), (by_id[below[0]]["slug"], None),
                           (top, by_id[compare["frontier"][0][0]]["provider"])):
        _, page = get(server, f"/compare/{slug}/below" + (f"/{provider}" if provider else ""))
        assert f"<title>{by_slug[slug]['name']} vs {just_below(slug, provider)['name']} benchmark scores · benchgap</title>" in page
        assert "is the model" in page or "is the strongest model" in page
    # the frontier model of one provider (a provider that has one)
    provider = by_id[compare["frontier"][0][0]]["provider"]
    _, scoped = get(server, f"/compare/{model['slug']}/from/{provider}")
    assert "rank #" in scoped
    assert f"<title>{model['name']} vs {pick(model['slug'], provider)['name']} benchmark scores · benchgap</title>" in scoped
    for path in ["/b/no-such/benchmark", "/model/no-such-model", "/calibration/999999", "/calibration/no-such/bench/to/no-such/other", "/no-such-page",
                 "/compare/no-such-model", f"/compare/{model['slug']}/{model['slug']}",
                 f"/compare/{model['slug']}/from/no-such-provider"]:
        with pytest.raises(urllib.error.HTTPError) as err:
            get(server, path)
        body = err.value.read().decode()
        assert err.value.code == 404 and '<meta name="robots" content="noindex">' in body and 'rel="alternate"' not in body

    headers, sitemap = get(server, "/sitemap.xml")
    assert headers["Content-Type"].startswith("application/xml")
    index = get_json(server, "/api/v1/")
    n = index["counts"]
    # the home benchmark's own page is not listed: its canonical URL is the home page's
    # and of the calibrations only those that make estimates: the others are noindex
    assert sitemap.count("<loc>") == 9 + n["benchmarks"] - 1 + n["models"] + sum(m["n_estimates"] > 0 for m in mappings)
    assert f"<loc>{mapping['page']}</loc>" in sitemap
    if unused:
        assert f"<loc>{unused['page']}</loc>" not in sitemap
        quiet = get(server, urllib.parse.urlsplit(unused["page"]).path)[1]
        assert '<meta name="robots" content="noindex">' in quiet and "Fitted on" in quiet
    assert f"<loc>{model['page']}</loc>" in sitemap and "<lastmod>" in sitemap
    home = get_json(server, "/data/site.json")["meta"]["home"]
    assert f"<loc>https://benchgap.net/b/{home}</loc>" not in sitemap
    # every calibration page lists the models it was fitted on, estimates or not
    page = get(server, urllib.parse.urlsplit(mapping["page"]).path)[1]
    assert "<h2 class=\"h2\">Fitted on</h2>" in page and page.count("<tr>") >= mapping["n_models"] + 1


def test_llms_txt(server):
    headers, llms = get(server, "/llms.txt")
    assert headers["Content-Type"].startswith("text/markdown") and llms.startswith("# benchgap\n\n> benchgap is")
    benchmarks = get_json(server, "/api/v1/benchmarks.json")["benchmarks"]
    assert all(f"]({b['page']}.md)" in llms for b in benchmarks)
    assert "## Compare models" in llms and "/compare/{a}/{b}.md" in llms
    assert "## Paper" in llms and "https://doi.org/10.21203/rs.3.rs-11552635/v1" in llms
    assert "as collected by BenchLM.ai" in llms   # the source the API's data_notice names
    _, full = get(server, "/llms-full.txt")
    assert all(f"\n## {b['label']}\n" in full for b in benchmarks)
    keys = {b["key"] for b in benchmarks}
    scores = [s for s in get_json(server, "/api/v1/scores.json")["scores"] if s["benchmark"] in keys]
    assert full.count("\n| ") - full.count("\n| # |") == len(scores)


def test_markdown_pages(server):
    """A page's Markdown: its tables as Markdown tables, its links to the other pages' Markdown."""
    model, other = get_json(server, "/api/v1/models.json")["models"][:2]
    _, md = get(server, f"/model/{model['slug']}.md")
    assert f"# {model['name']} benchmark scores\n" in md and "| Benchmark | Score | Source |\n|---|---|---|\n" in md
    assert re.search(r"\]\(https://benchgap\.net/b/[^)]+\.md\)", md)
    _, md = get(server, f"/compare/{model['slug']}/{other['slug']}.md")
    assert f"# {model['name']} vs {other['name']}\n" in md and "| Δ (pp) |" in md
    assert get(server, f"/compare/{model['slug']}/from.md")[1].startswith(f"# {model['name']} vs ")
    # benchgap's own paper heads the publications page, its BibTeX a code block
    _, md = get(server, "/publications.md")
    assert "## The benchgap paper\n\n[Mind the Gap:" in md and "(https://doi.org/10.21203/rs.3.rs-11552635/v1)" in md
    assert "```\n@misc{suli2026mindthegap," in md and 'S{\\"u}li' in md
    # an unknown page's Markdown is a 404, and only pages have one
    for path in ["/model/no-such-model.md", "/llms.txt.md"]:
        with pytest.raises(urllib.error.HTTPError) as e:
            get(server, path)
        assert e.value.code == 404, path


# -- search (Api::search) ------------------------------------------------------------------------

def _listed(server, kind):
    """the models or benchmarks the site lists: all the API holds"""
    return get_json(server, f"/api/v1/{kind}.json")[kind]


def _search(server, **params):
    """A search: its HTTP status and document (300, 400 and 404 are JSON too)."""
    try:
        with urllib.request.urlopen(server + "/api/v1/search?" + urllib.parse.urlencode(params)) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        assert e.headers["Content-Type"].startswith("application/json")
        return e.code, json.loads(e.read())


def _key(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def test_search_exact(server):
    models = _listed(server, "models")
    model = next(m for m in models if "-" in m["slug"] and not any(
        o is not m and _key(m["slug"]) in (_key(o["slug"]), _key(o["name"])) for o in models))
    # the slug, the name in any case, the name without its punctuation: the same model
    for q in (model["slug"], model["name"].upper(), model["slug"].replace("-", ""), model["name"].replace("-", " ")):
        status, doc = _search(server, model=q)
        assert status == 200 and doc["model"]["slug"] == model["slug"], q
        assert doc["model"]["url"] == model["url"] and doc["model"]["page"] == model["page"]
    # an exact name wins over the longer ones containing it
    short, long_ = next((a, b) for a in models for b in models if a is not b and _key(a["name"]) in _key(b["name"]))
    assert _search(server, model=short["name"])[1]["model"]["slug"] == short["slug"]
    assert _search(server, model=long_["name"])[1]["model"]["slug"] == long_["slug"]
    # a benchmark by its name, its key or its label; a part of a name that only one has
    benches = _listed(server, "benchmarks")
    bench = benches[0]
    for q in (bench["name"], bench["key"], bench["label"], bench["label"].lower().replace("-", " ")):
        status, doc = _search(server, benchmark=q)
        assert status == 200 and doc["benchmark"]["key"] == bench["key"], q
    unique = next(b for b in benches if sum(_key(b["label"])[:8] in _key(o["label"]) + _key(o["key"]) for o in benches) == 1)
    assert _search(server, benchmark=_key(unique["label"])[:8])[1]["benchmark"]["key"] == unique["key"]
    # a Greek letter or a superscript has its plain spelling
    assert php("echo Benchgap\\Api::searchKey('τ²-Bench results');") == "tau2benchresults"


def test_search_ambiguous_and_missing(server):
    models = _listed(server, "models")
    # a part of several names: 300, with each match's search, which finds it
    part = next(p for p in ("claude", "gpt", "gemini", "a") if sum(p in _key(m["name"]) for m in models) > 1)
    status, doc = _search(server, model=part, benchmark=_listed(server, "benchmarks")[0]["key"])
    assert status == 300 and doc["error"] == "ambiguous" and doc["param"] == "model" and doc["query"] == part
    assert len(doc["matches"]) == min(doc["n_matches"], 20) > 1 and "hint" in doc
    match = doc["matches"][0]
    assert "benchmark=" in match["search"]   # the other parameter kept
    # (a score, or none on that benchmark: either way of that model)
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(match["search"]).query))
    status, found = _search(server, **query)
    assert status in (200, 404) and found.get("error") in (None, "no_score") and found["model"]["slug"] == match["slug"]
    # no name like it: 404 with the closest ones, each with its search
    status, doc = _search(server, model=models[0]["name"] + " zz")
    assert status == 404 and doc["error"] == "not_found" and len(doc["did_you_mean"]) == 5
    assert doc["did_you_mean"][0]["slug"] == models[0]["slug"] and doc["did_you_mean"][0]["search"].startswith("https://benchgap.net/api/v1/search?model=")
    status, doc = _search(server, benchmark="zzqqxx")
    assert status == 404 and doc["param"] == "benchmark" and all("label" in d for d in doc["did_you_mean"])
    # no name at all, or a bad limit: 400, with how a search is made
    for params in ({}, {"model": "  "}, {"benchmark": "x", "limit": "0"}, {"benchmark": "x", "limit": "501"}, {"benchmark": "x", "limit": "ten"}):
        status, doc = _search(server, **params)
        assert status == 400 and doc["usage"]["examples"] and doc["usage"]["docs"] == "https://benchgap.net/api.md", params
    # every example finds something
    for _, url in get_json(server, "/api/v1/")["search"]["examples"]:
        with urllib.request.urlopen(url.replace("https://benchgap.net", server)) as r:
            assert r.status == 200


def test_search_single_score(server):
    listed = {b["key"] for b in _listed(server, "benchmarks")}
    labels = {b["key"]: b["label"] for b in get_json(server, "/api/v1/benchmarks.json")["benchmarks"]}
    scores = [s for s in get_json(server, "/api/v1/scores.json")["scores"] if s["benchmark"] in listed]
    for want in (next(s for s in scores if s["source"] == "measured"), next(s for s in scores if s["source"] == "estimated")):
        status, doc = _search(server, model=want["model"], benchmark=want["benchmark"])
        row = next(s for s in get_json(server, f"/api/v1/models/{want['model']}.json")["scores"] if s["benchmark"] == want["benchmark"])
        e = row["estimate"]
        assert status == 200 and doc["model"]["slug"] == want["model"] and doc["benchmark"]["key"] == want["benchmark"]
        assert (doc["score"], doc["source"]) == (row["score"], row["source"])
        assert doc["confidence"] == (e and e["confidence"]) and doc["error_pp"] == (e and e["error_pp"])
        assert doc["reasons"] == (e and e["reasons"])
        assert doc["from"] == (e and [{"benchmark": labels[i["benchmark"]], "score": i["score"]} for i in e["inputs"]])
        assert doc["data_notice"].startswith("Measured scores: data from BenchLM.ai")
    # a model and a benchmark that exist, with no score: 404 no_score, pointing at the model's scores
    benches = _listed(server, "benchmarks")
    have = {(s["model"], s["benchmark"]) for s in scores}
    model, bench = next((m, b) for m in _listed(server, "models") for b in benches if (m["slug"], b["key"]) not in have)
    status, doc = _search(server, model=model["slug"], benchmark=bench["key"])
    assert status == 404 and doc["error"] == "no_score" and doc["model_scores"].endswith(f"search?model={model['slug']}")
    # a model's scores: each listed benchmark it has one on, by label; a leaderboard: highest first, limit rows
    status, doc = _search(server, model=want["model"])
    assert status == 200 and doc["n_scores"] == len(doc["scores"]) == sum(s["model"] == want["model"] for s in scores)
    assert [r["label"] for r in doc["scores"]] == sorted((r["label"] for r in doc["scores"]), key=str.lower)
    status, doc = _search(server, benchmark=want["benchmark"], limit=2)
    board = get_json(server, f"/api/v1/benchmarks/{want['benchmark']}.json")["scores"]
    assert status == 200 and doc["limit"] == 2 and [r["rank"] for r in doc["scores"]] == [1, 2]
    assert [r["score"] for r in doc["scores"]] == [s["score"] for s in board][:2]


def test_search_small(server):
    # the biggest answers stay small enough for an agent's fetch tool to keep whole
    model = max(_listed(server, "models"), key=lambda m: m["n_measured"] + m["n_estimated"])
    bench = max(_listed(server, "benchmarks"), key=lambda b: b["n_measured"] + b["n_estimated"])
    for params in ({"model": model["slug"]}, {"benchmark": bench["key"]}, {"model": "a"}, {"model": "zzqqxx"}, {}):
        _, doc = _search(server, **params)
        assert len(json.dumps(doc, ensure_ascii=False, separators=(",", ":"))) < 20_000, params


def test_api_shows_only_the_site(server):
    """The API holds what the site shows: the listed benchmarks, their scores and the models
    with one, and the calibrations between listed benchmarks; the unlisted ones are not found."""
    whole = get_json(server, "/data/benchgap.json")
    hidden_model = next(m for m in whole["models"] if not m["listed"])
    hidden_bench = next(b for b in whole["benchmarks"] if not b["listed"] and "#" not in b["key"])
    listed = {b["id"] for b in whole["benchmarks"] if b["listed"]}
    key = {b["id"]: b["key"] for b in whole["benchmarks"]}
    models = get_json(server, "/api/v1/models.json")["models"]
    benches = get_json(server, "/api/v1/benchmarks.json")["benchmarks"]
    assert {m["slug"] for m in models} == {m["slug"] for m in whole["models"] if m["listed"]}
    assert {b["key"] for b in benches} == {key[i] for i in listed}
    scores = get_json(server, "/api/v1/scores.json")["scores"]
    assert len(scores) == sum(s["b"] in listed for s in whole["scores"]) and {s["benchmark"] for s in scores} <= {b["key"] for b in benches}
    assert len(get(server, "/api/v1/scores.csv")[1].strip().splitlines()) == len(scores) + 1
    mappings = get_json(server, "/api/v1/mappings.json")["mappings"]
    assert {(m["from"], m["to"]) for m in mappings} == {(key[m["from"]], key[m["to"]]) for m in whole["mappings"] if m["from"] in listed and m["to"] in listed}
    ids = {m["id"] for m in mappings}
    estimates = [s for s in scores if s["estimate"]]
    assert all(s["estimate"]["mapping_id"] in ids | {None} for s in estimates)
    # it is what its calibration says of the score it was given, and its ± is that calibration's error
    one = {m["id"]: m for m in mappings}
    for s in estimates:
        e = s["estimate"]
        if e["mapping_id"] is not None:
            m = one[e["mapping_id"]]
            assert (e["kind"], e["method"], m["to"]) == ("univariate", m["method"], s["benchmark"])
            assert [i["benchmark"] for i in e["inputs"]] == [m["from"]]
            assert e["error_pp"] == m["loo_rmse_pp"]
        assert e["inputs"]
    for path in (f"/api/v1/models/{hidden_model['slug']}.json", f"/api/v1/benchmarks/{hidden_bench['key']}.json",
                 f"/b/{hidden_bench['key']}.md", f"/model/{hidden_model['slug']}.md", f"/data/model/{hidden_model['slug']}.json",
                 f"/data/b/{hidden_bench['key']}.json"):
        with pytest.raises(urllib.error.HTTPError) as err:
            get(server, path)
        assert err.value.code == 404, path
    for params in ({"model": hidden_model["slug"]}, {"benchmark": hidden_bench["key"]}):
        status, doc = _search(server, **params)
        assert status in (300, 404) and doc["error"] != "no_score", params
        names = {d.get("slug") or d.get("name") for d in doc.get("did_you_mean", []) + doc.get("matches", [])}
        assert hidden_model["slug"] not in names and hidden_bench["key"].split("/")[0] not in names
    # a search's leaderboard and model scores: as the API's
    bench = max(benches, key=lambda b: b["n_measured"])
    _, board = _search(server, benchmark=bench["key"], limit=500)
    assert board["n_scores"] == len(board["scores"]) == len(get_json(server, f"/api/v1/benchmarks/{bench['key']}.json")["scores"])
    _, mine = _search(server, model=models[0]["slug"])
    assert len(mine["scores"]) == len(get_json(server, f"/api/v1/models/{models[0]['slug']}.json")["scores"])
    # no method, mapping or curve in any of them
    row = {"score", "source", "confidence", "error_pp"}
    assert all(set(r) <= row | {"rank", "model", "name"} for r in board["scores"])
    assert all(set(r) <= row | {"benchmark", "label"} for r in mine["scores"])
    text = json.dumps([board, mine])
    for field in ("method", "mapping_id", "curve", "equation", "inputs", "extrapolated", "kind"):
        assert f'"{field}"' not in text, field


def test_search_typos(server):
    """A name a letter from one listed name (same digits) is read as it, with a note; every row
    has the same fields."""
    models = _listed(server, "models")
    keys = [_key(m["name"]) for m in models]
    # a letter dropped from a name no other listed name is near
    model = next(m for m, k in zip(models, keys) if len(k) > 4 and not any(o != k and abs(len(o) - len(k)) <= 2 and o[:3] == k[:3] for o in keys))
    typo = model["name"][:1] + model["name"][2:]
    status, doc = _search(server, model=typo)
    assert status == 200 and doc["model"]["slug"] == model["slug"] and model["name"] in doc["note"], typo
    # never another version: digits that differ are no typo
    versioned = next((m for m in models if any(c.isdigit() for c in m["name"])), None)
    if versioned:
        other = "".join(str((int(c) + 1) % 10) if c.isdigit() else c for c in versioned["name"])
        status, doc = _search(server, model=other)
        assert not (status == 200 and "note" in doc), other
    # exact names carry no note
    assert "note" not in _search(server, model=model["slug"])[1]
    # one shape for a score everywhere: confidence and error_pp, null on a measured one
    _, mine = _search(server, model=models[0]["slug"])
    _, board = _search(server, benchmark=_listed(server, "benchmarks")[0]["key"])
    for row in mine["scores"] + board["scores"]:
        assert {"confidence", "error_pp"} <= set(row) and (row["confidence"] is None) == (row["source"] == "measured")


def test_api_404_hints(server):
    """An unknown API path answers JSON naming the search and the docs; a wrong model or
    benchmark in it, the closest listed ones."""
    model = next(m for m in _listed(server, "models") if "-" in m["slug"])
    bench = _listed(server, "benchmarks")[0]
    for path, field, want in [
        ("/api/v1/nope", None, None),
        ("/api/v1/models", None, None),
        (f"/api/v1/models/{model['slug'].replace('-', '')}.json", "slug", model["slug"]),
        (f"/api/v1/benchmarks/{bench['name']}.json", "key", bench["key"]),
        (f"/api/v1/benchmarks/{bench['name']}/v99.json", "key", bench["key"]),
    ]:
        with pytest.raises(urllib.error.HTTPError) as err:
            get(server, path)
        assert err.value.code == 404 and err.value.headers["Content-Type"].startswith("application/json"), path
        assert err.value.headers["Access-Control-Allow-Origin"] == "*"
        doc = json.loads(err.value.read())
        assert doc["message"] == "404 Not Found" and doc["search"].startswith("https://benchgap.net/api/v1/search?model=")
        assert doc["docs"] == "https://benchgap.net/api.md" and doc["endpoints"]["models"] == "https://benchgap.net/api/v1/models.json"
        if field:
            assert doc["did_you_mean"][0][field] == want, path
    # any path under /api/ answers the JSON 404, pointing at v1
    with pytest.raises(urllib.error.HTTPError) as err:
        get(server, "/api/v2/models.json")
    assert err.value.code == 404 and json.loads(err.value.read())["hint"].startswith("The API is at /api/v1/.")
    # the data documents keep their plain 404
    with pytest.raises(urllib.error.HTTPError) as err:
        get(server, "/data/model/no-such-model.json")
    assert "search" not in json.loads(err.value.read())


def test_agent_hint_on_pages(server):
    """Agents reading a page as text learn of the search: in every page's <main> (people see it
    only if app.js fails), in llms.txt and on the API page."""
    hint = "AI agents: query scores by name at <code>https://benchgap.net/api/v1/search?model={model}&amp;benchmark={benchmark}</code>"
    model = _listed(server, "models")[0]
    for path in ["/", "/matrix", "/api", "/method", f"/model/{model['slug']}", "/no-such-page"]:
        try:
            body = get(server, path)[1]
        except urllib.error.HTTPError as e:
            body = e.read().decode()
        main = body[body.index('<main id="main"'):body.index("</main>")]
        assert hint in main, path
    _, llms = get(server, "/llms.txt")
    assert llms.index("## Query the API") < llms.index("## Pages")
    examples = get_json(server, "/api/v1/")["search"]["examples"]
    assert all(f"]({url})" in llms for _, url in examples)
    _, md = get(server, "/api.md")
    assert "## Search" in md and all(url in md for _, url in examples) and '"source":' in md
    # the API page's own data: the search's examples
    api = get_json(server, "/data/api.json")
    assert api["search"] == examples and (api["search_limit"], api["search_max"]) == (50, 500)


def test_search_odd_input(server):
    # bytes that are not UTF-8, in a search or an API path: still the JSON 404, the bad bytes replaced
    status, doc = _search(server, model=b"\xff")
    assert status == 404 and doc["query"] == "\ufffd"
    with pytest.raises(urllib.error.HTTPError) as err:
        get(server, "/api/v1/%FF")
    assert err.value.code == 404 and json.loads(err.value.read())["path"] == "/api/v1/\ufffd"


def test_search_examples_without_the_home_benchmark():
    """The examples need no home benchmark: a listed one stands in; a label is typed as it is
    spelled (τ² as tau2), so each example finds what it names."""
    bench = {"id": 1, "key": "tau2-bench/current", "label": "τ²-bench results", "listed": True, "capability": "c", "harness": "h",
             "source_url": "", "description": None, "n_measured": 1, "n_estimated": 0}
    other = bench | {"id": 2, "key": "bench-x/current", "label": "Bench X"}
    model = {"id": 1, "slug": "m-1", "name": "M 1", "listed": True, "provider": "p", "n_measured": 1, "n_estimated": 0}
    data = {"benchmarks": [bench, other], "models": [model], "mappings": [], "cross_multi_mappings": [],
            "scores": [{"m": 1, "b": 1, "v": 0.5, "s": "m"}, {"m": 1, "b": 2, "v": 0.4, "s": "m"}],
            "meta": {"generated_at": "", "retrieved_at": "", "harnesses": [], "counts": {}, "home": "no-such/current", "providers": {}}}
    out = json.loads(php(
        f"$api = new Benchgap\\Api(json_decode({json.dumps(json.dumps(data))}, true)); $out = [];"
        " foreach ($api->searchExamples() as [$what, $url]) { parse_str(parse_url($url, PHP_URL_QUERY), $q); $out[] = [$url, $api->search($q)[0]]; }"
        " echo json_encode($out);"
    ))
    assert [status for _, status in out] == [200, 200, 200] and "benchmark=tau2%20bench%20results" in out[0][0]
