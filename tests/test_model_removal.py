"""scripts/model_removal_test.py: whole models removed, and their scores estimated without them."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from benchgap.db import connect

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "model_removal_test.py"
spec = importlib.util.spec_from_file_location("model_removal_test", SCRIPT)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def test_a_hidden_score_has_no_part_in_its_estimate(writable_db):
    slug = writable_db.execute(
        "SELECT m.slug FROM models m JOIN scores s ON s.model_id = m.id WHERE s.source = 'measured'"
        " GROUP BY m.id ORDER BY COUNT(*) DESC, m.slug LIMIT 1").fetchone()[0]
    copies = []
    for changed in (False, True):
        conn = connect(":memory:")
        writable_db.backup(conn)
        hidden = script.remove(conn, [slug])
        assert conn.execute(
            "SELECT COUNT(*) FROM scores s JOIN models m ON m.id = s.model_id WHERE m.slug = ?", (slug,)
        ).fetchone()[0] == 0
        if changed:
            hidden[slug][max(hidden[slug])] = 0.123
        rows = script.estimate(conn, hidden)
        assert len(rows) == len(hidden[slug])
        copies.append({r["benchmark"]: r for r in rows})
        conn.close()
    name = next(b for b, r in copies[1].items() if r["measured"] == 0.123)
    assert copies[0][name]["estimate"] is not None
    assert copies[0][name]["estimate"] == copies[1][name]["estimate"]
    # but the others may use it
    assert any(copies[0][b]["estimate"] != copies[1][b]["estimate"] for b in copies[0])


def test_summary(monkeypatch):
    rows = [
        {"measured": 0.50, "estimate": 0.52, "stated_error": 0.03, "average": 0.40, "place": 0.05},
        {"measured": 0.50, "estimate": 0.42, "stated_error": 0.03, "average": 0.40, "place": 0.95},
        {"measured": 0.50, "estimate": None, "stated_error": None, "average": 0.40},
    ]
    assert script.summary(rows)["mean_bias_of_the_weakest_tenth_pp"] is None     # one score says little
    monkeypatch.setattr(script, "GROUP", 1)
    s = script.summary(rows)
    assert (s["scores"], s["estimated"]) == (3, 2)
    assert s["mean_error_pp"] == s["median_error_pp"] == pytest.approx(5)
    assert s["within_5_pp"] == s["within_stated_error"] == 0.5
    assert s["mean_error_of_the_average_pp"] == pytest.approx(10)
    assert (s["mean_bias_pp"], s["mean_bias_of_the_weakest_tenth_pp"], s["mean_bias_of_the_strongest_tenth_pp"]) == pytest.approx((-3, 2, -8))


def test_the_same_models_are_chosen_when_a_new_one_comes(tmp_path):
    def choose(n):
        seed = tmp_path / "seed.csv"
        seed.write_text("model_slug,release\n" + "".join(f"m-{i},2026-12-01\n" * 3 for i in range(n)) + "old,2025-01-01\n" * 3 + "few,2026-12-01\n")
        return script.choose(seed, 10, "2026-10-01", 3, 1)
    before, after = choose(50), choose(51)
    assert len(before) == 10 and len(set(before) & set(after)) >= 9 and not {"old", "few"} & set(after)
    assert before == choose(50)


def test_bad_estimates_are_told():
    good = {"estimated": 500, "mean_error_pp": 5.9, "within_stated_error": 0.54, "mean_error_of_the_average_pp": 12.0, "mean_bias_pp": 0.5,
            "mean_bias_of_the_weakest_tenth_pp": 1.5, "mean_bias_of_the_strongest_tenth_pp": None}
    assert script.bad(good) == []
    for change in ({"mean_error_pp": 8.5, "mean_error_of_the_average_pp": 20.0}, {"within_stated_error": 0.39}, {"within_stated_error": 0.71}, {"mean_error_of_the_average_pp": 8.0}, {"mean_bias_pp": -3.5}, {"mean_bias_of_the_weakest_tenth_pp": 9.0}, {"estimated": 0}):
        assert len(script.bad({**good, **change})) == 1, change
