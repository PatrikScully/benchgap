"""Is what a source sent today plausible? Against its last good rows, before it replaces them.

The thresholds are judgement, set when there was no history to fit them to. A
real change that trips one is accepted once by hand: fetch --accept ID.
"""
from __future__ import annotations

import math
from dataclasses import replace
from datetime import date

from .baseline import artificial_analysis
from .rows import AA_MARK, TIERS, Row, blocked, require

ROUNDING = 1e-6
MIN_KEPT = 0.90         # of a source's last good rows
MAX_BOARD_LOSS = 0.20   # of a board's rows, for a board with at least BOARD_ROWS of them
BOARD_ROWS = 10
MOVED = 0.10            # a score that moved by more than this (10 pp) moved a lot:
MAX_MOVED = 0.05        # ... at most this share of the common scores may, or fewer than MIN_MOVED
MIN_MOVED = 5
BIG_MOVE = 0.20         # worth a warning by itself
SCALE = 50              # a board's 90th percentile that changes by this factor changed its unit
SCALE_ABOVE = 0.05      # ... if it was above this
LEAP = 0.40             # a score that moves by more than this is shown from the second day it is there
UNIT = (50, 200)        # a score that became so many times smaller or larger: a percentage taken as a fraction
UNIT_ABOVE = 0.05       # ... if the larger one is above this
BAD_ROWS = 0.01         # a source may have this share of rows that cannot be used, or one among ten; more, and it is refused
MEMORY = 30             # days: the numbers of rows are also compared with the highest of this time, or a source
SHRUNK = 0.80           # that loses a little every day would never be noticed: below this share of it, a warning
MAX_RELEASE_DAYS = 7    # a model's release date that moves by more is a new snapshot under an old name


def valid(rows: list[Row], benchmarks: set[str]) -> tuple[list[Row], dict[tuple[str, str], str]]:
    """What holds for every source, on any day: nothing here can be accepted by hand. Returns the rows
    that can be used, and by model and benchmark what is wrong with the others; raises if they are many."""
    closed = artificial_analysis({r.benchmark for r in rows})
    good, bad = [], {}
    for r in rows:
        what = f"{r.model} on {r.benchmark}"
        require(r.benchmark in benchmarks, f"{what}: a benchmark neither the site nor the adapter knows")
        require(r.benchmark not in closed, f"{what}: a benchmark of Artificial Analysis")
        if why := _unusable(r):
            bad[r.model, r.benchmark] = f"{what}: {why}"
        else:
            good.append(replace(r, score=min(1.0, max(0.0, r.score))))
    allowed = max(1, int(BAD_ROWS * len(rows))) if len(rows) >= 10 else 0
    require(len(bad) <= allowed, f"{len(bad)} of {len(rows)} rows cannot be used: {'; '.join(list(bad.values())[:3])}")
    return good, bad


def _unusable(r: Row) -> str:
    """Why a row cannot be used, or ''."""
    if not r.model:
        return "no model"
    if not (math.isfinite(r.score) and -ROUNDING <= r.score <= 1 + ROUNDING):
        return f"{r.score} is not a fraction in [0, 1]"
    if not r.source_url.startswith("https://") or blocked(r.source_url):
        return f"source {r.source_url!r}"
    if r.tier not in ("", *TIERS):
        return f"tier {r.tier!r}"
    if any(AA_MARK.search(x) for x in (r.source_url, r.setting, r.model, r.name, r.publisher)):
        return "names Artificial Analysis"
    return ""


def _p90(scores: list[float]) -> float:
    return sorted(scores)[int(0.9 * (len(scores) - 1))]


def _moved(new: dict, old: dict) -> str:
    """Too many scores that moved a lot? Then what is wrong, else ''."""
    common = new.keys() & old.keys()
    n = sum(abs(new[k] - old[k]) > MOVED for k in common)
    if n < MIN_MOVED or n <= MAX_MOVED * len(common):
        return ""
    return f"{n} of {len(common)} scores moved by more than {MOVED * 100:.0f} pp"


def boards(rows: list[Row], last: list[Row], frozen: dict[str, list[float]]) -> tuple[dict[str, str], list[str]]:
    """Each board against its last good rows: what is wrong by board, and warnings.

    frozen: the baseline's scores by benchmark, to tell a wrong unit on a board's first day too.
    Rows that are held do not count.
    """
    new, old = _by_board(rows), _by_board(last)
    failed, warnings = {}, []
    for b in sorted(new.keys() | old.keys()):
        now, was = new.get(b, {}), old.get(b, {})
        scores = list(was.values()) or frozen.get(b, [])
        if len(now) >= MIN_MOVED and len(scores) >= MIN_MOVED and (p := _p90(scores)) > SCALE_ABOVE:
            if not p / SCALE < (q := _p90(list(now.values()))) < p * SCALE:
                failed[b] = f"another unit? 90th percentile {p:.4f} before, {q:.4f} now"
                continue
        if was and len(now) < (1 - MAX_BOARD_LOSS) * len(was):
            why = f"{len(now)} rows, {len(was)} the last time"
            if len(was) >= BOARD_ROWS:
                failed[b] = why
                continue
            warnings.append(f"{b}: {why}")
        if why := _moved(now, was):
            failed[b] = why
            continue
        warnings += [f"{m} on {b}: {was[m] * 100:.1f}% before, {now[m] * 100:.1f}% now"
                     for m in sorted(now.keys() & was.keys()) if abs(now[m] - was[m]) > BIG_MOVE]
    return failed, warnings


def _by_board(rows: list[Row]) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for r in rows:
        if not r.held:
            out.setdefault(r.benchmark, {})[r.model] = r.score
    return out


def singles(rows: list[Row], last: list[Row], waiting: dict[str, dict], day: str) -> tuple[list[Row], dict[str, dict], list[str]]:
    """Scores whose change is hard to believe, one by one: they keep their last good value.

    waiting: those of the last fetch, {"model on benchmark": {since, score, why}}. A leap is taken over
    when it is still there on another day; one that looks like another unit only by hand.
    Returns the rows, those that wait now, and the ones in another unit (a problem).
    """
    old = {(r.model, r.benchmark): r for r in last if not r.held}
    out, now, units = [], {}, []
    for r in rows:
        was = old.get((r.model, r.benchmark))
        why = "" if was is None or r.held else _unbelievable(r.score, was.score)
        what = f"{r.model} on {r.benchmark}"
        before = waiting.get(what, {})
        same = before and abs(before["score"] - r.score) <= MOVED
        if why == "a leap" and same and before["since"] < day:
            why = ""
        if not why:
            out.append(r)
            continue
        out.append(was)
        now[what] = {"since": before["since"] if same else day, "score": round(r.score, 6), "why": why}
        if why != "a leap":
            units.append(f"{what}: {why}, {was.score * 100:.2f}% before, {r.score * 100:.2f}% now")
    return out, now, units


def _unbelievable(new: float, old: float) -> str:
    low, high = sorted((new, old))
    if high > UNIT_ABOVE and low > 0 and UNIT[0] <= high / low <= UNIT[1]:
        return "another unit?"
    return "a leap" if high - low > LEAP else ""


def most(history: dict[str, int], day: str) -> int:
    """The highest number of the last MEMORY days, {day: number}."""
    return max((n for d, n in history.items() if days(d, day) <= MEMORY), default=0)


def remember(history: dict[str, int], day: str, n: int) -> dict[str, int]:
    return {d: k for d, k in sorted({**history, day: n}.items()) if days(d, day) <= MEMORY}


def whole(rows: list[Row], last: list[Row], min_rows: int) -> None:
    """The whole source against its last good rows; raises on a change too big to believe."""
    new, old = ({(r.model, r.benchmark): r.score for r in rs if not r.held} for rs in (rows, last))
    if not old:
        require(len(new) >= min_rows, f"{len(new)} rows on the first run, expected at least {min_rows}")
        return
    require(len(new) >= MIN_KEPT * len(old), f"{len(new)} rows, {len(old)} the last time")
    why = _moved(new, old)
    require(not why, why)


def days(a: str, b: str) -> int:
    """Days between two YYYY-MM-DD dates; 0 if either is not one."""
    try:
        return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)
    except ValueError:
        return 0
