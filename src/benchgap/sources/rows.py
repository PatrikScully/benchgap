"""What an adapter returns, and what it is given."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field, fields, replace
from datetime import date
from typing import Callable, Optional
from urllib.parse import urlsplit

# Artificial Analysis's results may not be reused, and benchlm.ai is no longer a source. Neither
# arrives by another route: aggregators that mix them in are closed too (and their subdomains)
BLOCKED_HOSTS = (
    "artificialanalysis.ai", "benchlm.ai", "llm-stats.com", "benchleader.com", "venturebeat.com",
)
MAX_GONE = 3            # boards that may leave a source's list on one day: more, and the list is not whole
MAX_TEXT = 500          # characters of any text from a source
# what is no text in one line: control characters, line ends and halves of a character, which cannot be saved
NOT_TEXT = re.compile(r"[\x00-\x20\x7f-\xa0\u2028\u2029\ud800-\udfff]+")
AA_MARK = re.compile(r"artificial[\W_]*analysis|(?<![a-z0-9])aa(?![a-z0-9])", re.I)


class SourceError(Exception):
    """A source, or one of its boards, is not as expected: its last good rows stay."""
    status: Optional[int] = None        # of the HTTP answer, if that was the reason


def require(ok: object, why: str) -> None:
    if not ok:
        raise SourceError(why)


def reason(e: Exception) -> str:
    """An exception as the report tells it. A SourceError says it all; the others need their type: KeyError: 'Overall'."""
    return str(e) if isinstance(e, SourceError) else f"{type(e).__name__}: {e}"


def fraction(percentage: float, whose: str) -> float:
    """A source's percentage as a score."""
    require(type(percentage) in (int, float) and 0 <= percentage <= 100, f"{whose}: {percentage!r} is not a percentage")
    return round(percentage / 100, 6)


def blocked(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return any(host == b or host.endswith("." + b) for b in BLOCKED_HOSTS)


def tidy(text: object) -> str:
    """One line of plain text that can be saved, read back and printed, whatever a source sent."""
    return NOT_TEXT.sub(" ", str(text)).strip()[:MAX_TEXT]


def real_date(text: str) -> str:
    """A date as YYYY-MM-DD, or '' if it is not one: 2026-12-99."""
    try:
        return text if date.fromisoformat(text).isoformat() == text else ""
    except ValueError:
        return ""


def tidied(x):
    """A Row, Known or Board with tidy text, and without dates that do not exist."""
    text = {f.name: tidy(v) for f in fields(x) if isinstance(v := getattr(x, f.name), str)}
    return replace(x, **{**text, **{f: real_date(text[f]) for f in ("release", "run_date") if f in text}})


@dataclass(frozen=True)
class Row:
    """One score, as its source gives it. The model is not matched to the site's here."""
    model: str              # the source's own name or id of the model, unchanged
    benchmark: str          # benchgap's name of the benchmark
    score: float            # a fraction in [0, 1]
    source_url: str         # the page or file this score is on
    rank: float = 0         # which of a model's runs on a benchmark to take: the highest rank,
                            # then the highest score, then the newest run
    setting: str = ""       # effort, harness or variant, in the source's words
    run_date: str = ""      # when it was run or reported, YYYY-MM-DD
    # about the model, for one the site does not have yet and to check a match
    name: str = ""          # its display name
    release: str = ""       # its release date, YYYY-MM-DD
    publisher: str = ""     # who made it; several are separated by commas
    tier: str = ""          # one of TIERS, if not its source's (sources.json)
    held: str = ""          # why a person has to look at it first: reported, never merged
    retrieved_at: str = ""  # set by run.fetch; an adapter only hands on that of a last good row it returns again


@dataclass(frozen=True)
class Board:
    """A benchmark the site did not have."""
    label: str
    capability: str         # one of CAPABILITIES: calibrations never cross them
    url: str
    description: str
    harness: str            # who ran it: 'epoch-ai', 'vals-ai', or 'published'


@dataclass(frozen=True)
class Known:
    """What a source tells of a model, with or without a score: it names a new model of another
    source (the same key, identity.key), and counts as the second source that has it."""
    model: str
    name: str = ""
    release: str = ""
    publisher: str = ""


# how much a score is worth, best first: of two for one model and benchmark, the first is shown
TIERS = ("independent", "vendor-reported", "archived")

CAPABILITIES = (
    "agentic-terminal", "agentic-tool", "coding", "knowledge", "math", "instruction-following",
    "multilingual", "vision", "long-context", "general",
)


@dataclass
class Context:
    """What an adapter can know besides its source, and where it reports everything but rows."""
    today: str
    last_good: list[Row] = field(default_factory=list)
    resolve: Callable[[str], Optional[str]] = lambda name: None  # the source's model name -> the site's slug
    baseline: dict[tuple[str, str], float] = field(default_factory=dict)  # (slug, benchmark) -> frozen score
    last_models: list[Known] = field(default_factory=list)      # the catalogue of the last good fetch
    was_closed: frozenset[str] = frozenset()                    # the boards that were closed already
    accepted: bool = False                                      # a person says that today's big change is real
    # filled by the adapter
    upstream: str = ""                                      # the source's own version: a commit, an ETag
    models: list[Known] = field(default_factory=list)       # a catalogue of models, if the source has one
    boards: dict[str, Board] = field(default_factory=dict)  # new benchmarks found today
    dropped: Counter = field(default_factory=Counter)
    failed: dict[str, str] = field(default_factory=dict)
    closed: dict[str, str] = field(default_factory=dict)
    reviews: dict[str, str] = field(default_factory=dict)

    def drop(self, reason: str, n: int = 1) -> None:
        """Count rows left out on purpose; the counts go into the report."""
        if n:
            self.dropped[reason] += n

    def fail(self, benchmark: str, why: object) -> None:
        """One board cannot be read: it keeps its last good rows, the other boards go on."""
        self.failed[benchmark] = reason(why) if isinstance(why, Exception) else str(why)

    def close(self, benchmark: str, why: str) -> None:
        """The source no longer runs this board: its scores stay, as archived."""
        self.closed[benchmark] = why

    def gone(self, boards: dict[str, str]) -> None:
        """Close the boards that the source does not list any more (board -> why), unless they are so many
        that the list itself must be wrong."""
        new = sorted(boards.keys() - self.was_closed)
        require(self.accepted or len(new) <= MAX_GONE, f"{len(new)} boards are gone at once: {', '.join(new)}")
        self.closed.update(boards)

    def review(self, what: str, why: str) -> None:
        """Something new that no rule covers, a board or a metric: a person decides."""
        self.reviews[what] = why


def percentages(rows: list[Row], what: str = "the scores") -> list[Row]:
    """The rows of a source that gives percentages, unless it gives fractions now: then all are next to 0."""
    require(any(r.score > 0.01 for r in rows), f"{what} are fractions now, not percentages")
    return rows


def order(row: Row) -> tuple:
    """Sort key: of a model's rows on one benchmark, the greatest is the one to use."""
    return (row.rank, row.score, row.run_date, row.model, row.source_url)


def best(rows: list[Row]) -> list[Row]:
    """One row per (model as the source names it, benchmark), a held one only without another."""
    out: dict[tuple[str, str], Row] = {}
    for r in rows:
        key = (r.model, r.benchmark)
        if key not in out or (not r.held, *order(r)) > (not out[key].held, *order(out[key])):
            out[key] = r
    return [out[key] for key in sorted(out)]
