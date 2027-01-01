"""scripts/model_removal_test.py: whole models removed, and their scores estimated without them."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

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
        conn = writable_db
        if not changed:
            hidden = script.remove(conn, [slug])
            assert conn.execute(
                "SELECT COUNT(*) FROM scores s JOIN models m ON m.id = s.model_id WHERE m.slug = ?", (slug,)
            ).fetchone()[0] == 0
            target = max(hidden[slug])
        else:
            hidden[slug][target] = 0.123
        rows = script.estimate(conn, {slug: hidden[slug]})
        assert len(rows) == len(hidden[slug])
        copies.append({r["benchmark"]: r for r in rows})
        conn.execute("DELETE FROM scores")
        conn.execute("DELETE FROM models WHERE slug LIKE '% without %'")
    name = next(b for b, r in copies[1].items() if r["measured"] == 0.123)
    assert copies[0][name]["estimate"] is not None
    assert copies[0][name]["estimate"] == copies[1][name]["estimate"]
    # but the others may use it
    assert any(copies[0][b]["estimate"] != copies[1][b]["estimate"] for b in copies[0])


def test_summary():
    rows = [
        {"measured": 0.50, "estimate": 0.52, "stated_error": 0.03, "average": 0.40},
        {"measured": 0.50, "estimate": 0.42, "stated_error": 0.03, "average": 0.40},
        {"measured": 0.50, "estimate": None, "stated_error": None, "average": 0.40},
    ]
    s = script.summary(rows)
    assert (s["scores"], s["estimated"]) == (3, 2)
    assert s["mean_error_pp"] == s["median_error_pp"] == pytest.approx(5)
    assert s["within_5_pp"] == s["within_stated_error"] == 0.5
    assert s["mean_error_of_the_average_pp"] == pytest.approx(10)
