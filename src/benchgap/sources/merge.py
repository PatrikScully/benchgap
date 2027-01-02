"""The seed CSV: the frozen baseline with every source's last good rows merged onto it.

One score per model and benchmark. Which one:

- on a board that a source continues (the same measurement by the same publisher: its
  adapter's CONTINUES), the source's score replaces the frozen one;
- on any other board of the baseline, sources only add the scores that are missing, and
  only if they measure the same thing: where both have a score, most must agree (AGREE);
- of several sources, the one of the better tier (rows.TIERS), then the one that comes
  first in sources.json: the benchmark's owner, independent runners, model makers, models.dev.

The frozen scores that were found to be wrong (withheld.json) are left out, and the same score from a source
too. No other frozen score is ever deleted: one that a source had replaced and then withdrew is
shown again, as archived. Nothing is ever written to Artificial Analysis's boards.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Optional

from . import adapters, baseline, checks, registry
from .boards import MIN_MODELS
from .identity import CATALOGUE, MAX_DATE_GAP, Identity, key, model_key
from .rows import Board, Known, Row, TIERS, order, reason, require
from .run import boards, dead, warn
from .store import CHANGE_FIELDS, LIVE_FIELDS, MODEL_FIELDS, Store

COLUMNS = [*baseline.FIELDS, "data_source", "tier"]
SAME = 0.01             # two scores within 1 pp are the same measurement
AGREE = 0.70            # of the scores a source shares with a frozen board, before it may add to it
ROUNDED = 0.0006        # a change below 0.06 pp is the same score with more or fewer digits
AGREE_MIN = 5           # ... if it shares at least this many; fewer are only reported
FEW = 3                 # scores of one model from one source: if more than half of so many go at once, it is reported
FAR, FAR_ERRORS = 0.15, 2       # a new score this far from the site's estimate, and this many times its ±, is reported


@dataclass
class Merged:
    """The merged rows, and all that the report tells about them."""
    rows: list[dict] = field(default_factory=list)
    changes: list[dict] = field(default_factory=list)
    created: list[dict] = field(default_factory=list)
    boards: dict[str, tuple[str, Board]] = field(default_factory=dict)          # new ones shown: (source, board)
    replaced: int = 0
    used: Counter = field(default_factory=Counter)                              # scores by source
    unmatched: dict[tuple[str, str, str], Counter] = field(default_factory=lambda: defaultdict(Counter))
    agreement: dict[tuple[str, str], tuple[int, int]] = field(default_factory=dict)  # (source, board) -> same, shared
    differs: list[tuple[str, str, str, float, float]] = field(default_factory=list)  # source, model, board, frozen, its
    reviews: list[tuple[str, str, str]] = field(default_factory=list)           # source, what, why
    withheld: dict[tuple[str, str], str] = field(default_factory=dict)          # frozen scores left out: why
    far: list[tuple[str, str, str, float, float, float]] = field(default_factory=list)  # source, model, board, its, estimate, error


def merge(store: Store, frozen: list[dict], identity: Identity, day: str,
          estimates: Optional[dict[tuple[str, str], tuple[float, float]]] = None) -> Merged:
    """Merge the last good rows of every enabled source onto the baseline's rows.

    estimates: those the site has now, with their errors (baseline.site_estimates).
    """
    out = Merged()
    entries, modules = registry(), adapters()
    place = {sid: i for i, sid in enumerate(entries)}
    frozen_boards = {r["benchmark"]: r for r in reversed(frozen)}
    wrong = {k: float(r["score"]) for r in frozen if (k := (r["model_slug"], r["benchmark"])) in baseline.withheld()}
    out.withheld = {k: why for k, why in baseline.withheld().items() if k in wrong}
    frozen = [r for r in frozen if (r["model_slug"], r["benchmark"]) not in wrong]
    old = {(r["model_slug"], r["benchmark"]): r for r in frozen}

    given: dict[str, list[Row]] = {}
    known: dict[str, list[Known]] = defaultdict(list)
    for sid in modules:
        try:
            given[sid], known[sid] = store.rows(sid), store.known(sid)
        except Exception as e:      # a file that cannot be read must not take the other sources with it
            given.pop(sid, None)
            warn(f"{sid} is left out", e)
            out.reviews.append((sid, "the whole source", reason(e)))
        if not given.get(sid):
            warn(f"{sid} is left out", "no good rows yet")
        out.reviews += [(sid, what, why) for what, why in sorted(store.about(sid).get("reviews", {}).items())]
    _create(out, store, given, known, entries, identity, day)
    dates = _dates(given, known, identity)
    release = {**dates, **identity.releases}

    # each source's score for each of the site's models and benchmarks
    candidates: dict[tuple[str, str], list[tuple[int, int, str, Row]]] = defaultdict(list)
    board_of: dict[str, tuple[str, Board]] = {}
    for sid, rows in given.items():
        about, adapter = store.about(sid), modules[sid]
        chosen: dict[tuple[str, str], Row] = {}
        for r in rows:
            if r.held:
                out.unmatched["held", key(r.model), r.held][sid] += 1
                continue
            m = identity.resolve(r.model, sid, r.publisher, r.release)
            if m.slug is None:
                if m.status != "unknown":       # the unknown ones are in _create's list
                    out.unmatched[m.status, model_key(r.model), m.reason][sid] += 1
                continue
            k = (m.slug, r.benchmark)
            if k in wrong and abs(r.score - wrong[k]) < ROUNDED:
                continue
            if k not in chosen or order(r) > order(chosen[k]):
                chosen[k] = r
        new = boards(adapter, about)
        for name in new:
            require(board_of.setdefault(name, (sid, new[name]))[0] == sid, f"{name} is a board of two sources")
        shut = _different(out, sid, chosen, old, adapter.CONTINUES)
        for k, r in chosen.items():
            if k[1] in shut:
                continue
            tier = "archived" if k[1] in about.get("closed", {}) or dead(about, day, k[1]) else r.tier or entries[sid]["tier"]
            candidates[k].append((TIERS.index(tier), place[sid], sid, r))
        _newest(about, chosen, {**identity.first_seen, **release})
    store.save()

    on_board = Counter(b for _, b in candidates if b in board_of)
    shown = {r["benchmark"] for r in store.table("live.csv")}       # (one that is shown does not go for a single score)
    for name, n in sorted(on_board.items()):
        if n < MIN_MODELS - (name in shown):
            out.reviews.append((board_of[name][0], f"{board_of[name][1].label} ({name})", f"only {n} of the site's models on it"))
        else:
            out.boards[name] = board_of[name]

    added = []
    for k in sorted(candidates):
        slug, benchmark = k
        if benchmark in board_of and benchmark not in out.boards:
            continue
        # a frozen score is replaced by a source that continues its board, or it stays
        usable = [c for c in candidates[k] if k not in old or benchmark in modules[c[2]].CONTINUES]
        if not usable:
            continue
        tier, _, sid, r = min(usable, key=lambda c: c[:3])
        about_board = frozen_boards.get(benchmark) or _metadata(benchmark, out.boards[benchmark][1])
        model = {"model_slug": slug, "model_name": identity.names[slug], "release": release.get(slug) or identity.first_seen.get(slug, "")}
        row = {**about_board, **model, "score": f"{r.score:.6f}", "source_url": r.source_url,
               "retrieved_at": r.retrieved_at, "data_source": sid, "tier": TIERS[tier]}
        out.used[sid] += 1
        if k in old:
            old[k] = row
            out.replaced += 1
        else:
            added.append(row)
            value, error = (estimates or {}).get(k, (r.score, 0.0))
            if abs(r.score - value) > max(FAR, FAR_ERRORS * error):
                out.far.append((sid, *k, r.score, value, error))
    for k, r in old.items():
        if "data_source" not in r:
            old[k] = {**r, "release": r["release"] or release.get(k[0], ""),
                      "data_source": baseline.SOURCE, "tier": "archived"}
            out.used[baseline.SOURCE] += 1
    added.sort(key=lambda r: (place[r["data_source"]], r["model_slug"], r["benchmark"]))
    out.rows = [*old.values(), *added]
    _check(out, frozen, entries)
    _changes(out, store, frozen, day)
    return out


def _create(out: Merged, store: Store, given: dict[str, list[Row]], catalogues: dict[str, list[Known]], entries: dict,
            identity: Identity, day: str) -> None:
    """Make the models the site does not have, where it is clear that they are new (Identity.create)."""
    unknown: dict[str, list[tuple[str, Row]]] = defaultdict(list)
    for sid, rows in given.items():
        for r in rows:
            if not r.held and identity.resolve(r.model, sid, r.publisher, r.release).status == "unknown":
                unknown[model_key(r.model)].append((sid, r))
    known: dict[str, list[tuple[str, Known]]] = defaultdict(list)
    for sid in given:
        for m in catalogues[sid]:
            if (k := model_key(m.model)) in unknown:
                known[k].append((sid, m))
    seen = store.seen()
    models = store.table("models.csv")
    for k, rows in sorted(unknown.items()):
        measured = {sid for sid, r in rows if (r.tier or entries[sid]["tier"]) == "independent"}
        days = [seen.get((sid, k), "") for sid in measured]
        made = identity.create(rows, known[k], bool(measured), min(days) if all(days) and days else "", day)
        if isinstance(made, dict):
            out.created.append(made)
        else:
            for sid, _ in rows:
                out.unmatched["unknown", k, made][sid] += 1
    if out.created:
        store.keep_table("models.csv", [*models, *out.created], MODEL_FIELDS)


def _different(out: Merged, sid: str, chosen: dict[tuple[str, str], Row], old: dict, continues: set[str]) -> set[str]:
    """Compare with the frozen scores. Returns the frozen boards on which this source measures something else."""
    shared: dict[str, list[bool]] = defaultdict(list)
    for (slug, b), r in sorted(chosen.items()):
        if (slug, b) in old:
            was = float(old[slug, b]["score"])
            shared[b].append(same := abs(r.score - was) <= SAME + 1e-9)
            if not same:
                out.differs.append((sid, slug, b, was, r.score))
    shut = set()
    for b, same in shared.items():
        out.agreement[sid, b] = (sum(same), len(same))
        if b not in continues and len(same) >= AGREE_MIN and sum(same) < AGREE * len(same):
            shut.add(b)
            out.reviews.append((sid, b, f"{sum(same)} of the {len(same)} scores it shares with the site agree: nothing is added"))
    return shut


def _dates(given: dict[str, list[Row]], catalogues: dict[str, list[Known]], identity: Identity) -> dict[str, str]:
    """The release dates of the models that the baseline has none for, where the sources that give one agree.

    The catalogue's comes first. They are shown, but no name is matched by them (Identity.releases).
    """
    found: dict[str, list[str]] = defaultdict(list)
    for sid in sorted(given, key=lambda sid: sid != CATALOGUE):
        for x in [*catalogues[sid], *given[sid]]:
            if x.release and (slug := identity.resolve(x.model, sid, x.publisher, x.release).slug) \
                    and slug not in identity.releases:
                found[slug].append(x.release)
    return {slug: dates[0] for slug, dates in found.items() if all(checks.days(dates[0], d) <= MAX_DATE_GAP for d in dates)}


def _newest(about: dict, chosen: dict[tuple[str, str], Row], dates: dict[str, str]) -> None:
    """Note the newest model a source has, for the data's status."""
    release = {slug: dates.get(slug) or r.release for (slug, _), r in chosen.items()}
    if release:
        slug = max(release, key=lambda s: (release[s], s))
        about.update(newest_model=slug, newest_release=release[slug])


def _metadata(name: str, b: Board) -> dict:
    return {"benchmark": name, "version": "current", "label": b.label, "featured": "", "capability": b.capability,
            "unit": "fraction", "harness": b.harness, "description": b.description}


def _check(out: Merged, frozen: list[dict], entries: dict) -> None:
    """The merged rows, before they are written: what the steps above promise."""
    keys = Counter((r["model_slug"], r["benchmark"]) for r in out.rows)
    require(max(keys.values()) == 1, f"two scores for {keys.most_common(1)[0][0]}")
    require(out.used[baseline.SOURCE] == len(frozen) - out.replaced, "frozen scores are missing")
    was = {(r["model_slug"], r["benchmark"]): r["score"] for r in frozen}
    harness: dict[str, str] = {}
    closed = baseline.artificial_analysis({r["benchmark"] for r in out.rows})
    for r in out.rows:
        what = f"{r['model_slug']} on {r['benchmark']}"
        k = (r["model_slug"], r["benchmark"])
        require(r["data_source"] in entries and r["source_url"] and r["retrieved_at"], f"{what}: no source, page or date")
        require(harness.setdefault(r["benchmark"], r["harness"]) == r["harness"], f"{r['benchmark']} has two harnesses")
        if r["data_source"] == baseline.SOURCE:
            require(r["score"] == was.get(k), f"{what}: not the frozen score")
        else:
            require(r["benchmark"] not in closed, f"{what}: a board of Artificial Analysis")


def _changes(out: Merged, store: Store, frozen: list[dict], day: str) -> None:
    """What the site will show differently from the last load (live.csv), and the live rows of this one (next.csv)."""
    was = {(r["model_slug"], r["benchmark"]): (r["score"], "") for r in frozen}
    last = store.table("live.csv")
    before = {**was, **{(r["model_slug"], r["benchmark"]): (r["score"], r["data_source"]) for r in last}}
    now = {(r["model_slug"], r["benchmark"]): (r["score"], r["data_source"]) for r in out.rows}
    for k in sorted(before.keys() | now.keys()):
        a, b = before.get(k, ("", "")), now.get(k, ("", ""))
        if a[0] != b[0]:
            kind = ("added" if not a[0] else "removed" if not b[0]
                    else "rounded" if abs(float(a[0]) - float(b[0])) < ROUNDED else "changed")
            out.changes.append(dict(zip(CHANGE_FIELDS, (day, f"score {kind}", *k, a[0], b[0], b[1] or a[1]))))
    for what, at in (("model", 0), ("benchmark", 1)):
        source = {k[at]: v[1] for k, v in {**before, **now}.items()}
        for kind, names in (("new", {k[at] for k in now} - {k[at] for k in before}),
                            ("lost", {k[at] for k in before} - {k[at] for k in now})):
            out.changes += [dict(zip(CHANGE_FIELDS, (day, f"{kind} {what}", *(("", n) if at else (n, "")), "", "", source[n])))
                            for n in sorted(names)]
    _gone(out, last, day)
    store.keep_table("next.csv", [{f: r[f] for f in LIVE_FIELDS} for r in out.rows if r["data_source"] != baseline.SOURCE], LIVE_FIELDS)
    store.keep_table("next-changes.csv", out.changes, CHANGE_FIELDS)


def _gone(out: Merged, last: list[dict], day: str) -> None:
    """Note the boards closed since the last load, and the models that lost most of their scores from one source:
    renamed there, most likely, and nothing else tells."""
    live = lambda rows: {r["benchmark"]: r["data_source"] for r in rows if r["tier"] == "independent"}  # noqa: E731
    was, now = live(last), live(out.rows)
    closed = {r["benchmark"] for r in out.rows} & was.keys() - now.keys()
    out.changes += [dict(zip(CHANGE_FIELDS, (day, "closed benchmark", "", b, "", "", was[b]))) for b in sorted(closed)]
    before, after = (Counter((r["data_source"], r["model_slug"]) for r in rows) for rows in (last, out.rows))
    for (sid, slug), n in sorted(before.items()):
        if n >= FEW and after[sid, slug] < n / 2:
            why = f"{n} scores of it at the last load, {after[sid, slug]} now: renamed or withdrawn?"
            warn(f"{sid}: {slug}", why)
            out.reviews.append((sid, slug, why))
