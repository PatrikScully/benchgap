"""New benchmarks that a source brings by itself, without a person adding them first.

An adapter offers one only if its source states the metric: a fraction or a
percentage where more is better. Its capability comes from the rules below, read
and agreed on; what they do not cover is 'general', where it calibrates little but
harms nothing. merge.py publishes it once enough of the site's models are on it.
"""
from __future__ import annotations

import re

from .rows import Board

MIN_MODELS = 5      # models of the site on a new benchmark, before it is taken in (the site lists it once enough are measured: publish.LISTED)

# the first match in a benchmark's name counts; words that could mean two things are left out
CAPABILITY_RULES = [
    (r"terminal[- ]?bench", "agentic-terminal"),
    (r"long[- ]?context|longbench|\bmrcr\b|needle", "long-context"),
    (r"multilingual|\bmmmlu\b", "multilingual"),
    (r"\bif[- ]?(bench|eval)\b|instruction[- ]following", "instruction-following"),
    (r"\bmmmu|multimodal|\bvision|\bvideo|\bimage|\bchart", "vision"),
    (r"\bswe\b|\bswe[- ]?(bench|atlas|marathon)|\bcod(e|ing)\b|codebench|programming|\bioi\b", "coding"),
    (r"math|\baime\b|olympiad|\bproof|\bhmmt\b|theorem|erd[oő]s", "math"),
    (r"\bgpqa\b|\bmmlu|\bhle\b|simpleqa|humanity.s last exam", "knowledge"),
    (r"\bagent(s|ic)?\b|\bosworld\b|browsecomp|computer[- ]use|\btool[- ]?(use|calling)\b", "agentic-tool"),
]


def capability(name: str) -> str:
    return next((c for pattern, c in CAPABILITY_RULES if re.search(pattern, name, re.I)), "general")


def found(label: str, url: str, harness: str, runner: str) -> Board:
    """A benchmark nobody has described yet."""
    return Board(label, capability(label), url, f"{label}, as run by {runner}.", harness)
