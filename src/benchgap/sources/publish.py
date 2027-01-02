"""Around a load: is the finished database fit to replace the site's, and what to remember after it."""
from __future__ import annotations

import sqlite3

from . import adapters, checks
from .rows import SourceError
from .store import CHANGE_FIELDS, LIVE_FIELDS, Store

KEPT_LATELY = 0.95      # of the most measured scores in the last month's loads
KEPT = {"measured": 0.98, "estimated": 0.90, "listed": 0.90}    # of the last load, or the new one is refused

# of a listed benchmark: estimates, models, measured ones and their share in % (Snapshot::LISTED, web/src/Snapshot.php)
MIN_ESTIMATED, MIN_LISTED, MIN_MEASURED, MIN_MEASURED_PCT = 1, 10, 8, 10
LISTED = (f"SELECT version_id FROM scores GROUP BY version_id HAVING SUM(source = 'gapfilled') >= {MIN_ESTIMATED}"
          f" AND COUNT(DISTINCT model_id) >= {MIN_LISTED} AND SUM(source = 'measured') >= {MIN_MEASURED}"
          f" AND 100 * SUM(source = 'measured') >= {MIN_MEASURED_PCT} * COUNT(*)")


def counts(conn: sqlite3.Connection) -> dict[str, int]:
    n = dict(conn.execute("SELECT source, COUNT(*) FROM scores GROUP BY source").fetchall())
    return {"measured": n.get("measured", 0), "estimated": n.get("gapfilled", 0), "listed": len(conn.execute(LISTED).fetchall())}


def check(store: Store, conn: sqlite3.Connection, accept: bool = False) -> dict[str, int]:
    """Refuse a database that lost much since the last load, and write the sources' status into it."""
    now, last = counts(conn), store.manifest.get("load")
    if last and not accept:
        lost = [f"{k}: {now[k]}, {last[k]} in the last load" for k, share in KEPT.items() if now[k] < share * last[k]]
        highest = checks.most(store.manifest.get("loads", {}), last.get("date", ""))
        if now["measured"] < KEPT_LATELY * highest:
            lost.append(f"measured: {now['measured']}, {highest} within the last {checks.MEMORY} days")
        if lost:
            raise SourceError("; ".join(lost))
    for sid in adapters():
        a = store.about(sid)
        conn.execute("UPDATE data_sources SET fetched = ?, changed = ?, newest_model = ?, newest_release = ? WHERE id = ?",
                     (*(a.get(k) for k in ("fetched", "changed", "newest_model", "newest_release")), sid))
    conn.commit()
    if accept:
        store.manifest["loads"] = {}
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
    store.manifest["loads"] = checks.remember(store.manifest.get("loads", {}), day, store.manifest["load"].get("measured", 0))
    store.save()
    return len(changes)
