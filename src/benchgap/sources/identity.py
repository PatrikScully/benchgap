"""Which of the site's models is this? Default deny: a name is matched exactly or through a
reviewed table, never by likeness, and what is not matched is reported.

A model's name becomes a key (key()); the key is looked up, in this order, in the
source's own table (aliases/<id>.json, by the unchanged name first), in the shared one
(aliases/shared.json: deny, then accept) and among the site's slugs and names. Dates,
-instruct, -preview and the like are not stripped: a new snapshot must be seen first.

A model the site does not have is created only if it is clearly new (create());
everything else unknown waits in the report for a person, who adds an alias, a deny
or an approved model to shared.json.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from importlib import resources
from typing import Iterable, Optional

from .checks import MAX_RELEASE_DAYS, days
from .rows import Known, Row

EFFORT = re.compile(r"_(none|minimal|low|medium|high|xhigh|max|unknown|\d+K)$")
# the order of efforts, for Row.rank; a run that does not say is between medium and high
EFFORT_RANK = {"none": 0, "minimal": 1, "low": 2, "medium": 3, "": 3.5, "unknown": 3.5, "high": 4, "xhigh": 5, "max": 6}

MAX_DATE_GAP = 45       # days between a source's release date and the site's for one model
CREATE_AFTER = "2026-12-31"     # the baseline's date: an older model it lacks waits for a person
NEW_DAYS = 45           # ... unless every source that measured it got it later, and this soon after its release
MIN_BOARDS = 2          # a new model needs scores on this many benchmarks, or an independent one and a second source
NAME = re.compile(r"[A-Za-z0-9._:-]{2,60}")
SHOWN = re.compile(r"[^\W_][\w .,:+()/'’&·-]{1,59}")     # a name that can be shown: no markup
CATALOGUE = "models-dev"    # its names and release dates come before those of the sources that run benchmarks
# a name with one of these after its first word is a build, a snapshot or a mode of another model
MARKER = re.compile(
    r"20\d{6}|\d{6}|\d{4}|00\d|preview|exp|experimental|beta|early|fallback|fp8|fp16|bf16|nvfp4|awq|gptq|gguf|mlx"
    r"|exl2|int4|int8|q\d|[48]bit|w\d+a\d+|qat|oss|base|webapp|web|app|customtools|self|hosted|pre|release|latest"
    r"|instruct|chat|it|thinking|reasoning|non|highspeed|fast|together|modal|fireworks|tee|chutes|throughput"
    r"|optimized|unknown|promax|proxhigh|prohigh|prounknown"
)
# the site's provider of a model, from its name (Snapshot::PROVIDERS, web/src/Snapshot.php)
PROVIDERS = [
    (r"^Claude", "anthropic"), (r"^(GPT|o\d)", "openai"), (r"^Gemini", "google"), (r"^Grok", "xai"),
    (r"^DeepSeek", "deepseek"), (r"^GLM", "zhipu"), (r"^Qwen", "alibaba"), (r"^Kimi", "moonshot"),
    (r"^MiniMax", "minimax"), (r"^Mistral", "mistral"), (r"^Nemotron", "nvidia"), (r"^Muse", "meta"),
    (r"^MiMo", "xiaomi"), (r"^Step", "stepfun"),
]
CASE = {"gpt": "GPT", "glm": "GLM", "deepseek": "DeepSeek", "minimax": "MiniMax", "mimo": "MiMo",
        "longcat": "LongCat", "intellect": "INTELLECT", "ai": "AI"}


def key(name: str) -> str:
    return re.sub(r"[^a-z0-9+]+", "-", name.lower()).strip("-")


def split_effort(raw: str) -> tuple[str, str]:
    """'org/model_xhigh' -> ('model', 'xhigh')."""
    name = raw.strip().rsplit("/", 1)[-1]
    m = EFFORT.search(name)
    return (name[:m.start()], m[1]) if m else (name, "")


def model_key(raw: str) -> str:
    """What tells one model from another, however a source writes its name and effort."""
    return key(split_effort(raw)[0])


def full_name(name: str, maker: str) -> str:
    """Some sources leave out 'Claude': 'Opus 5.6'."""
    return f"Claude {name}" if maker.lower() == "anthropic" and not name.startswith("Claude") else name


def provider(name: str) -> str:
    return next((p for pattern, p in PROVIDERS if re.search(pattern, name)), "other")


def loose(k: str) -> str:
    """A key without sizes, a '.0' and a final version 1: 'beam-1-0' is 'beam', 'glm-5-1' is not 'glm-5'."""
    k = re.sub(r"-[ae]?\d+(-\d+)?[bme](?=-|$)", "", k)
    k = re.sub(r"(?<=\d)-0(?=-|$)", "", k)
    return re.sub(r"(?<=[a-z])-1$", "", k)


def display_name(name: str, raw: str) -> str:
    """A new model's name on the site: the source's, or one built from its id ('glm-6-1' -> 'GLM-6.1')."""
    if name:
        return re.sub(r"\s*\((latest|Reasoning)\)", "", name).strip()
    dotted = re.sub(r"(?<=-\d)-(?=\d(-|$))", ".", split_effort(raw)[0])
    words = [CASE.get(w.lower(), w if re.match(r"o\d", w) else w[:1].upper() + w[1:])
             for w in re.split(r"[-_ ]+", dotted)]
    return re.sub(r"^(GPT|GLM) (?=\d)", r"\1-", " ".join(words))


@dataclass(frozen=True)
class Match:
    slug: Optional[str]
    status: str             # matched, denied, held or unknown
    reason: str = ""


def _table(name: str) -> dict:
    path = resources.files(__package__) / "aliases" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


class Identity:
    """The site's models and the alias tables.

    models: (slug, name) of the baseline; releases: known release dates by slug;
    created: models made from the sources on earlier runs (models.csv of store.py).
    """

    def __init__(self, models: Iterable[tuple[str, str]], releases: Optional[dict[str, str]] = None,
                 created: Iterable[dict] = (), tables: Optional[dict[str, dict]] = None):
        self._tables = tables or {}
        self.shared = self._source("shared")
        self.names: dict[str, str] = {}
        self.index: dict[str, str] = {}
        self.releases = dict(releases or {})
        self.first_seen: dict[str, str] = {}    # instead of a release date no source gives
        for slug, name in models:
            self.add(slug, name)
        for slug, m in self.shared.get("approved_models", {}).items():
            self.add(slug, m["name"], m["release"])
        for m in created:
            self._made(m)

    def add(self, slug: str, name: str, release: str = "") -> None:
        for k in {key(slug), key(name)}:
            if self.index.setdefault(k, slug) != slug:
                raise ValueError(f"{k!r} is both {self.index[k]} and {slug}")
        self.names.setdefault(slug, name)
        if release:
            self.releases.setdefault(slug, release)

    def _source(self, sid: str) -> dict:
        if sid not in self._tables:
            self._tables[sid] = _table(sid)
        return self._tables[sid]

    def resolve(self, raw: str, sid: str, publisher: str = "", release: str = "") -> Match:
        k = model_key(raw)
        own = self._source(sid)
        for name in (raw.strip(), k):
            if name in own.get("deny", {}):
                return Match(None, "denied", own["deny"][name])
            if name in own.get("accept", {}):
                return self._check(own["accept"][name], publisher)    # the alias names this very snapshot
        if "_pro" in split_effort(raw)[0]:
            return Match(None, "denied", "a pro mode, not the model itself")
        if k in self.shared["deny"]:
            return Match(None, "denied", self.shared["deny"][k])
        slug = self.shared["accept"].get(k) or self.index.get(k)
        if slug is None:
            return Match(None, "unknown", "no model of this name")
        split = self.shared["thinking_split"]
        if slug in split or slug in split.values():
            return Match(None, "held", f"{slug}: the site keeps its thinking and plain runs apart")
        return self._check(slug, publisher, release)

    def _check(self, slug: str, publisher: str, release: str = "") -> Match:
        """A match by name, held if what the source says of the model does not fit."""
        if slug not in self.names:
            return Match(None, "unknown", f"{slug} is not on the site")
        want = provider(self.names[slug])
        if publisher and want != "other" and want not in self._publishers(publisher):
            return Match(None, "held", f"{slug} is {want}'s, the source says {publisher}")
        known = self.releases.get(slug, "")
        if days(release, known) > MAX_DATE_GAP and slug not in self.shared["date_exceptions"]:
            return Match(None, "held", f"{slug} was released on {known}, the source says {release}")
        return Match(slug, "matched")

    def _publishers(self, publisher: str) -> set[str]:
        return {self.shared["publishers"].get(p.strip().lower(), "other") for p in publisher.split(",")}

    def create(self, rows: list[tuple[str, Row]], known: list[tuple[str, Known]], independent: bool,
               first_seen: str, today: str) -> dict | str:
        """A new model from all there is on one unknown key, or why not.

        rows, known: its scores and catalogue entries, each with its source's id; independent: if
        a third party measured one of the scores; first_seen: the day it was new in such a source,
        which stands for a release date none of them gives ('' if it was there from the start).
        Returned as a line of models.csv, and added to the index: every source's name of the same
        key matches from now on.
        """
        # one key, but each source writes it its own way: 'grok/grok-5', 'Grok 5'
        names = [split_effort(r.model)[0].replace(" ", "-") for _, r in rows]
        raw = next(filter(NAME.fullmatch, names), names[0])
        k = key(raw)
        if not NAME.fullmatch(raw):
            return "not a model's id"
        about = [x for _, x in sorted([*known, *rows], key=lambda x: (x[0] != CATALOGUE, x[0]))]
        dates = [x.release for x in about if x.release]
        release = dates[0] if dates else first_seen if independent else ""
        if not release:
            return "no release date"
        if any(days(release, d) > MAX_RELEASE_DAYS for d in dates):
            return f"the sources disagree on its release ({', '.join(sorted(set(dates)))})"
        late = bool(first_seen) and release <= first_seen and days(release, first_seen) <= NEW_DAYS
        if not (release > CREATE_AFTER or late) or release > today:
            return f"released on {release}"
        if any(MARKER.fullmatch(w) for w in re.sub(r"-(20\d\d)-(\d\d)-(\d\d)(?=-|$)", r"-\1\2\3", k).split("-")[1:]):
            return "its name has a snapshot, build or mode in it"
        tables = [*self.index, *self.shared["accept"]]
        letters = k.replace("-", "")
        if any(letters == x.replace("-", "") for x in [*tables, *self.shared["deny"]]):
            return "a known name, written differently"
        if twin := next((x for x in tables if loose(x) == loose(k)), None):
            return f"close to {twin}"
        boards = {r.benchmark for _, r in rows}
        sources = {sid for sid, _ in [*rows, *known]}
        if len(boards) < MIN_BOARDS and not (independent and len(sources) > 1):
            return f"only {len(boards)} benchmark{'' if len(boards) == 1 else 's'}, in one source"
        publisher = next((x.publisher for x in about if x.publisher), "")
        name = display_name(next((x.name for x in about if x.name), ""), raw)
        if not SHOWN.fullmatch(name):
            return f"{name!r} is not a model's name"
        if not publisher or provider(name) not in self._publishers(publisher):
            return f"{name!r} does not look like a model of {publisher or 'an unnamed publisher'}"
        if key(name) in self.index:
            return f"the site has another {name}"
        made = {"slug": k, "name": name, "release": release, "release_basis": "" if dates else "first seen",
                "source": rows[0][0], "created": today}
        self._made(made)
        return made

    def _made(self, model: dict) -> None:
        self.add(model["slug"], model["name"], "" if model["release_basis"] else model["release"])
        if model["release_basis"]:
            self.first_seen[model["slug"]] = model["release"]


def check_table(table: dict, slugs: Iterable[str]) -> list[str]:
    """What is wrong with an alias table: for the tests."""
    slugs = set(slugs)
    both = sorted(table.get("accept", {}).keys() & table.get("deny", {}).keys())
    lost = sorted(v for v in table.get("accept", {}).values() if v not in slugs)
    return [f"both accepted and denied: {k}" for k in both] + [f"no such model: {v}" for v in lost]
