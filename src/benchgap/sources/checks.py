"""Is what a source sent today plausible? Against its last good rows, before it replaces them.

The thresholds are judgement, set when there was no history to fit them to. A
real change that trips one is accepted once by hand: fetch --accept ID.
"""
from __future__ import annotations

import math
from datetime import date

from .baseline import artificial_analysis
from .rows import AA_MARK, TIERS, Row, blocked, require

MIN_KEPT = 0.90         # of a source's last good rows
MAX_BOARD_LOSS = 0.20   # of a board's rows, for a board with at least BOARD_ROWS of them
BOARD_ROWS = 10
MOVED = 0.10            # a score that moved by more than this (10 pp) moved a lot:
MAX_MOVED = 0.05        # ... at most this share of the common scores may, or fewer than MIN_MOVED
MIN_MOVED = 5
BIG_MOVE = 0.20         # worth a warning by itself
SCALE = 50              # a board's 90th percentile that changes by this factor changed its unit
SCALE_ABOVE = 0.05      # ... if it was above this
MAX_RELEASE_DAYS = 7    # a model's release date that moves by more is a new snapshot under an old name


def valid(rows: list[Row], benchmarks: set[str]) -> None:
    """What holds for every source, on any day: nothing here can be accepted by hand."""
    closed = artificial_analysis({r.benchmark for r in rows})
    for r in rows:
        what = f"{r.model} on {r.benchmark}"
        require(r.model and r.benchmark in benchmarks, f"{what}: a benchmark neither the site nor the adapter knows")
        require(r.benchmark not in closed, f"{what}: a benchmark of Artificial Analysis")
        require(math.isfinite(r.score) and 0 <= r.score <= 1, f"{what}: {r.score} is not a fraction in [0, 1]")
        require(r.source_url.startswith("https://") and not blocked(r.source_url), f"{what}: source {r.source_url!r}")
        require(r.tier in ("", *TIERS), f"{what}: tier {r.tier!r}")
        require(not any(AA_MARK.search(x) for x in (r.source_url, r.setting, r.model, r.name, r.publisher)),
                f"{what}: names Artificial Analysis")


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
