"""The daily fetch: each source on its own, checked before it replaces its last good rows."""
from __future__ import annotations

import os
import sys
import time
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType
from typing import Iterable, Optional

from . import adapters, checks
from .http import Client
from .identity import Identity, model_key
from .rows import Board, Context, best, reason, require, tidied, tidy
from .store import Store, write

STALE_DAYS = 14         # a source this long on its last good rows
DEAD_DAYS = 30          # a source, or a board of it, without a good fetch for longer: its scores are archived
QUIET_DAYS = 7          # no source had a changed value for this long
# seconds: a source normally takes one to six minutes. All of them, when they are fetched one after the other
# by hand (the daily job has a machine for each)
SOURCE_TIME = 10 * 60
ALL_TIME = 40 * 60


def today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def warn(title: str, text: object) -> None:
    """A warning, as an annotation in GitHub Actions."""
    text = tidy(text)
    print(f"::warning title={title}::{text}" if os.environ.get("GITHUB_ACTIONS") else f"warning: {title}: {text}",
          file=sys.stderr)


def boards(adapter: ModuleType, about: dict) -> dict[str, Board]:
    """The new benchmarks a source brings: those its adapter names, and those it found."""
    return {**{name: Board(**b) for name, b in about.get("boards", {}).items()}, **adapter.BOARDS}


def fetch(store: Store, client: Client, frozen: list[dict], identity: Identity, day: str,
          only: Optional[str] = None, accept: Iterable[str] = ()) -> dict[str, str]:
    """Fetch the enabled sources. Returns what went wrong, by source: those keep their last good rows."""
    scores = {(r["model_slug"], r["benchmark"]): float(r["score"]) for r in frozen}
    by_board: dict[str, list[float]] = {}
    for (_, b), v in scores.items():
        by_board.setdefault(b, []).append(v)
    errors = {}
    end = time.monotonic() + ALL_TIME
    for sid, adapter in adapters().items():
        if only and sid != only:
            continue
        client.limit(min(SOURCE_TIME, end - time.monotonic()))
        try:
            _fetch(store, client, sid, adapter, scores, by_board, identity, day, sid in accept)
        except Exception as e:      # whatever it is, a bug in an adapter too: the other sources go on
            why = tidy(reason(e))
            errors[sid] = why
            store.about(sid)["error"] = {"date": day, "why": why}
            store.save()
            warn(f"{sid} keeps its last good rows", why)
        else:
            about = store.about(sid)
            print(f"{sid}: {about['rows']} rows")
            for b, why in sorted(about["failed"].items()):
                errors[sid] = f"{b}: {why}"
                warn(f"{sid}: a board keeps its last good rows", f"{b}: {why}")
            for w in about["warnings"]:
                warn(sid, w)
    return errors


def _fetch(store: Store, client: Client, sid: str, adapter: ModuleType, scores: dict[tuple[str, str], float],
           by_board: dict[str, list[float]], identity: Identity, day: str, accepted: bool) -> None:
    """One source. scores, by_board: the baseline's, by model and benchmark, and by benchmark."""
    about = store.about(sid)
    last = store.rows(sid)
    context = Context(today=day, last_good=last, baseline=scores,
                      last_models=store.known(sid), was_closed=frozenset(about.get("closed", {})), accepted=accepted,
                      resolve=lambda name: identity.resolve(name, sid).slug)
    rows = [replace(r, retrieved_at=r.retrieved_at or day) for r in best([tidied(r) for r in adapter.fetch(client, context)])]
    models = [tidied(m) for m in context.models]
    lines = lambda texts: {tidy(k): tidy(v) for k, v in texts.items()}  # noqa: E731
    fails, closes = lines(context.failed), lines(context.closed)

    old = by_board.keys()
    found = {**about.get("boards", {}), **{n: asdict(tidied(b)) for n, b in context.boards.items()}}
    new = boards(adapter, {"boards": found})
    require(not new.keys() & old, f"the site already has a benchmark named {', '.join(sorted(new.keys() & old))}")
    rows, bad = checks.valid(rows, old | new.keys())
    was_closed, usable = about.get("closed", {}), {r.benchmark for r in rows}
    # (what it had there before, if anything. Of a closed board one bad row is no return)
    rows += [r for r in last if (r.model, r.benchmark) in bad and (r.benchmark in usable or r.benchmark not in was_closed)]

    # a board that failed, or that the source closed and took down, keeps what it had
    rows = [r for r in rows if r.benchmark not in fails]
    here, had = {r.benchmark for r in rows}, {r.benchmark for r in last}
    own = adapter.CONTINUES | new.keys()        # elsewhere a source only fills gaps, and may take a score back
    fails = dict.fromkeys(had & own - here - closes.keys(), "no scores any more") | fails
    fails = {b: why for b, why in fails.items() if b not in was_closed}      # its page may be gone for good
    if accepted:        # it is no failure, a person says: closed, until it can be read again
        closes |= {b: fails.pop(b) for b in sorted(fails.keys() & had)}
    closed = {b: why for b, why in was_closed.items() if b not in here} | closes
    lost = closed.keys() - here
    before = [r for r in last if r.benchmark not in fails.keys() | lost]
    failed, warnings = ({}, ["a big change accepted by hand"]) if accepted else checks.boards(rows, before, by_board)
    for b in sorted(failed.keys() & was_closed.keys()):      # it came back broken: it stays closed
        warnings.append(f"{b} is closed, and what the source sends of it now is not used: {failed.pop(b)}")
        rows, closed[b] = [r for r in rows if r.benchmark != b], was_closed[b]
        lost = lost | {b}
    warnings += [f"{b} is closed, and archived on the site: {why}" for b, why in sorted(closes.items()) if b in had - was_closed.keys()]
    failed |= fails
    good = [r for r in rows if r.benchmark not in failed]
    require(good or had and had <= lost, "; ".join(f"{b}: {why}" for b, why in failed.items()) or "no rows")
    rows = good + [r for r in last if r.benchmark in failed.keys() | lost]
    waiting, units, history = {}, [], {}
    if not accepted:
        history = about.get("history", {})
        rows, waiting, units = checks.singles(rows, last, about.get("waiting", {}), day)
        warnings += [f"{what}: {w['score'] * 100:.1f}% now, kept back until another day" for what, w in waiting.items() if w["why"] == "a leap"]
        checks.whole(rows, last, adapter.MIN_ROWS)
        if (n := sum(not r.held for r in rows)) < checks.SHRUNK * (highest := checks.most(history, day)):
            warnings.append(f"{n} rows, {highest} within the last {checks.MEMORY} days: is it losing some every day?")

    value = lambda rs: {(r.model, r.benchmark, f"{r.score:.6f}") for r in rs if not r.held}  # noqa: E731
    _see(store, sid, [r.model for r in rows] + [m.model for m in models], day if last else "")
    store.keep(sid, rows, models, {
        "fetched": day,
        "changed": day if value(rows) != value(last) else about.get("changed", day),
        "upstream": tidy(context.upstream),
        "boards": {n: b for n, b in found.items() if n not in adapter.BOARDS},
        "closed": closed,
        "failed": failed,
        "failed_since": {b: about.get("failed_since", {}).get(b, day) for b in failed},
        "bad": lines({f"row {i}": why for i, why in enumerate([*bad.values(), *units], 1)}),
        "waiting": waiting,
        "history": checks.remember(history, day, sum(not r.held for r in rows)),
        "dropped": {tidy(why): n for why, n in context.dropped.items()},
        "reviews": lines(context.reviews),
        "warnings": [tidy(w) for w in warnings],
    })


def collect(store: Store, parts: dict[str, Path], day: str) -> None:
    """Put together what the sources' own jobs left, each run as fetch(only=its id) on a copy of this store.

    parts: the directory of each source that has one. A source without one has failed: its job was
    cut off, and its last good rows stay. So it was if its entry is still the one that the job began
    with, for a finished fetch, good or not, leaves its day there.
    """
    seen = store.seen()
    for sid in adapters():
        try:
            part = Store(parts[sid]) if sid in parts else None
            entry = part.manifest["sources"].get(sid) if part else None
            require(entry is not None and (entry != store.manifest["sources"].get(sid) or entry.get("fetched") == day),
                    "its job did not finish")
            part.rows(sid)          # as its manifest says, or this raises
            first = part.seen()
        except Exception as e:      # a damaged file of one source must not stop the others
            why = tidy(reason(e))
            store.about(sid)["error"] = {"date": day, "why": why}
            warn(f"{sid} keeps its last good rows", why)
            continue
        for name in (f"{sid}.csv", f"{sid}.models.csv"):
            if (part.root / name).exists():
                write(store.root / name, (part.root / name).read_bytes())
        store.manifest["sources"][sid] = part.about(sid)
        seen |= {k: d for k, d in first.items() if k[0] == sid}
    store.keep_seen(seen)
    store.save()


def _see(store: Store, sid: str, names: list[str], day: str) -> None:
    """Note when a source first had each model; '' for those it had on its first run."""
    seen = store.seen()
    for name in names:
        seen.setdefault((sid, model_key(name)), day)
    store.keep_seen(seen)


def dead(about: dict, day: str, benchmark: str = "") -> bool:
    """Whether a source, or one of its boards, has had no good fetch for so long that its scores are archived."""
    since = about.get("failed_since", {}).get(benchmark) if benchmark else None
    return any(d and checks.days(d, day) > DEAD_DAYS for d in (about.get("fetched"), since))


def problems(store: Store, day: str) -> list[str]:
    """What the run has to fail for, after the data is loaded: nothing of it may go unnoticed. What has been
    wrong for so long that it is archived (dead) is told once a week only, or it would hide what is new."""
    out = []
    changed = []
    for sid in adapters():
        about = store.about(sid)
        if dead(about, day):
            if (age := checks.days(about["fetched"], day)) % 7 == 0:
                out.append(f"{sid}: archived, no good fetch for {age} days (since {about['fetched']}): repair it or switch it off")
            continue
        if "error" in about:
            out.append(f"{sid}: {about['error']['why']}")
        for b, why in sorted(about.get("failed", {}).items()):
            if not dead(about, day, b):
                out.append(f"{sid}: {b}: {why}")
            elif checks.days(since := about["failed_since"][b], day) % 7 == 0:
                out.append(f"{sid}: {b}: archived, failing since {since}: {why}")
        out += [f"{sid}: {why}" for why in about.get("bad", {}).values()]
        if not about.get("fetched"):
            out.append(f"{sid}: never fetched")
            continue
        changed.append(about["changed"])
        if (age := checks.days(about["fetched"], day)) > STALE_DAYS:
            out.append(f"{sid}: STALE, no good fetch for {age} days (since {about['fetched']})")
    if changed and (age := checks.days(max(changed), day)) > QUIET_DAYS:
        out.append(f"no source had a changed value for {age} days (since {max(changed)})")
    return out
