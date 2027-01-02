"""Ways to read a repository that several adapters share."""
from __future__ import annotations

import csv
import os
import subprocess
from typing import Callable

from .http import Client
from .rows import Context, Row, SourceError


def git(folder: str, url: str, *args: str, timeout: float = 300) -> bytes:
    """What a git command in this folder prints. url: the repository it is about, for the error."""
    try:
        return subprocess.run(["git", "-C", folder, *args], check=True, capture_output=True, timeout=timeout,
                              env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}).stdout
    except (OSError, subprocess.SubprocessError) as e:
        said = getattr(e, "stderr", None) or b""
        raise SourceError(f"{url}: {said.decode(errors='replace').strip() or e}") from e


def clone(folder: str, url: str, *how: str, timeout: float = 300) -> str:
    """The newest commit of a repository's main branch, got into this folder without its files."""
    git(folder, url, "clone", "--quiet", "--depth=1", *how, "--no-checkout", "--branch=main", url, ".", timeout=timeout)
    return git(folder, url, "rev-parse", "HEAD").decode().strip()


def csv_boards(client: Client, context: Context, url: str, files: dict[str, str],
               board: Callable[[bytes, str, str, Context], list[Row]]) -> list[Row]:
    """The rows of a repository with a CSV per board (benchmark -> file): one that cannot be read fails alone."""
    rows, upstream = [], []
    for benchmark, file in files.items():
        try:
            answer = client.get(f"{url}/{file}", max_bytes=5_000_000)
            rows += board(answer.body, benchmark, file, context)
            upstream.append(answer.etag[:12])
        except (SourceError, ValueError, TypeError, csv.Error) as e:
            context.fail(benchmark, e)
    context.upstream = " ".join(upstream)
    return rows
