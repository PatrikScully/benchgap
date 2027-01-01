"""Around a load: is the finished database fit to replace the site's, and what to remember after it."""
from __future__ import annotations

import sqlite3

from . import adapters
from .rows import SourceError
from .store import CHANGE_FIELDS, LIVE_FIELDS, Store

KEPT = {"measured": 0.98, "estimated": 0.90, "listed": 0.90}    # of the last load, or the new one is refused

MIN_ESTIMATED, MIN_LISTED = 1, 10       # of a listed benchmark: estimates, models (Snapshot::LISTED, web/src/Snapshot.php)
LISTED = ("SELECT COUNT(*) FROM (SELECT version_id FROM scores GROUP BY version_id"
          f" HAVING SUM(source = 'gapfilled') >= {MIN_ESTIMATED} AND COUNT(DISTINCT model_id) >= {MIN_LISTED})")


def counts(conn: sqlite3.Connection) -> dict[str, int]:
    n = dict(conn.execute("SELECT source, COUNT(*) FROM scores GROUP BY source").fetchall())
    return {"measured": n.get("measured", 0), "estimated": n.get("gapfilled", 0), "listed": conn.execute(LISTED).fetchone()[0]}


def check(store: Store, conn: sqlite3.Connection, accept: bool = False) -> dict[str, int]:
    """Refuse a database that lost much since the last load, and write the sources' status into it."""
    now, last = counts(conn), store.manifest.get("load")
    if last and not accept:
        lost = [f"{k}: {now[k]}, {last[k]} in the last load" for k, share in KEPT.items() if now[k] < share * last[k]]
        if lost:
            raise SourceError("; ".join(lost))
    for sid in adapters():
        a = store.about(sid)
        conn.execute("UPDATE data_sources SET fetched = ?, changed = ?, newest_model = ?, newest_release = ? WHERE id = ?",
                     (*(a.get(k) for k in ("fetched", "changed", "newest_model", "newest_release")), sid))
    conn.commit()
    store.manifest["next"] = now
    store.save()
    return now


def loaded(store: Store, day: str) -> int:
    """After the load: what it changed goes into the change log. Returns the number of changes."""
    changes = store.table("next-changes.csv")
    if changes:
        name = f"changes/{day}.csv"
        store.keep_table(name, [*store.table(name), *changes], CHANGE_FIELDS)
        store.keep_table("next-changes.csv", [], CHANGE_FIELDS)
    store.keep_table("live.csv", store.table("next.csv"), LIVE_FIELDS)
    store.manifest["load"] = {**store.manifest.pop("next", store.manifest.get("load", {})), "date": day}
    store.save()
    return len(changes)
