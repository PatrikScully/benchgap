"""What a run did, in Markdown: for the job's summary, and for the person who reviews names."""
from __future__ import annotations

from collections import Counter

from . import registry
from .merge import Merged
from .run import dead, problems, today
from .store import Store

ROWS = 60       # of each list; the whole lists are in the data branch or come back tomorrow


def _table(head: list[str], rows: list[tuple]) -> list[str]:
    cell = lambda x: str(x).replace("|", "\\|").replace("\n", " ")  # noqa: E731
    out = ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    out += ["| " + " | ".join(map(cell, r)) + " |" for r in rows[:ROWS]]
    return [*out, *([f"\n... and {len(rows) - ROWS} more"] if len(rows) > ROWS else []), ""]


def _state(about: dict, day: str) -> str:
    if dead(about, day):
        return f"archived: no good fetch since {about['fetched']}"
    if "error" in about:
        return f"FAILED: {about['error']['why']}"
    return f"{len(about['failed'])} boards failed" if about.get("failed") else "good"


def status(store: Store, used: Counter | None = None, day: str = "") -> list[str]:
    """Each source's state: when it was last fetched and last changed, and its newest model."""
    rows, day = [], day or today()
    for sid, s in registry().items():
        a = store.about(sid)
        if s["frozen"]:
            rows.append((sid, s["tier"], s["frozen"], s["frozen"], "", (used or {}).get(sid, ""), "frozen"))
        elif s["enabled"]:
            newest = f"{a['newest_model']} ({a['newest_release'] or 'no date'})" if a.get("newest_model") else ""
            rows.append((sid, s["tier"], a.get("fetched", "never"), a.get("changed", ""), newest,
                         (used or {}).get(sid, a.get("rows", "")), _state(a, day)))
    return _table(["source", "tier", "last good fetch", "last changed value", "newest model", "scores", "state"], rows)


def report(store: Store, m: Merged, day: str) -> str:
    out = [f"# Data of {day}", "", *status(store, m.used, day)]
    if bad := problems(store, day):
        out += ["## Problems", "", *(f"- {p}" for p in bad), ""]

    if warnings := [f"- {sid}: {w}" for sid in registry() for w in store.about(sid).get("warnings", [])]:
        out += ["## Warnings", "", *warnings[:ROWS], ""]

    kinds = Counter(c["change"] for c in m.changes)
    out += ["## Changes since the last load", "", ", ".join(f"{n} x {k}" for k, n in sorted(kinds.items())) or "none", ""]
    shown = [c for c in m.changes if c["change"] not in ("score added", "score rounded")]
    if shown:
        out += _table(["change", "model", "benchmark", "before", "after", "source"],
                      [(c["change"], c["model"], c["benchmark"], c["before"], c["after"], c["source"]) for c in shown])
    if m.far:
        out += ["## New scores far from the site's estimate: read them on their pages", "", *_table(
            ["source", "model", "benchmark", "score", "estimate", "its error"],
            [(s, slug, b, *(f"{x:.4f}" for x in xs)) for s, slug, b, *xs in sorted(m.far, key=lambda f: -abs(f[3] - f[4]))])]
    if m.created:
        out += ["## New models, created by rule: check their names", "",
                *_table(["slug", "name", "release", "source"],
                        [(c["slug"], c["name"], " ".join(filter(None, (c["release"], c["release_basis"]))), c["source"]) for c in m.created])]

    out += ["## For review", ""]
    if m.reviews:
        out += _table(["source", "what", "why"], m.reviews)
    for status_, title in (("unknown", "Names of no model on the site (add an alias, a deny or an approved model to aliases/shared.json)"),
                           ("held", "Held: names that match, with something that does not fit"), ("denied", "Denied by the alias tables")):
        names = sorted(((sum(n.values()), k, why, ", ".join(sorted(n))) for (s, k, why), n in m.unmatched.items() if s == status_),
                       key=lambda x: (-x[0], x[1]))
        if names:
            out += [f"### {title}", "", *_table(["scores", "name", "why", "sources"], names)]

    if m.agreement:
        out += ["## Against the frozen scores", "", *_table(
            ["source", "benchmark", "within 1 pp", "shared"],
            [(sid, b, same, n) for (sid, b), (same, n) in sorted(m.agreement.items())])]
        out += _table(["source", "model", "benchmark", "frozen", "source's"],
                      [(s, slug, b, f"{x:.4f}", f"{y:.4f}") for s, slug, b, x, y in sorted(m.differs, key=lambda d: -abs(d[3] - d[4]))])
    if m.withheld:
        out += ["## Frozen scores left out as wrong (withheld.json)", "", *_table(
            ["model", "benchmark", "why"], [(*k, why) for k, why in sorted(m.withheld.items())])]
    dropped = [(sid, why, n) for sid in registry() for why, n in sorted(store.about(sid).get("dropped", {}).items())]
    if dropped:
        out += ["## Left out on purpose", "", *_table(["source", "why", "rows"], dropped)]
    return "\n".join(out) + "\n"
