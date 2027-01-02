"""The HTTP client of the adapters: polite, patient and bounded.

One request at a time and a pause between two to the same host; a retry only
where it can help, no sooner than the server asks (asked_wait); every answer
has a size limit and a deadline. HTTPS only, and never a blocked host
(rows.BLOCKED_HOSTS), not even through a redirect. And each source has a limited time
(limit()): one that hangs on every page must not take the others' time.
"""
from __future__ import annotations

import email.utils
import http.client
import json
import math
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Optional
from urllib.parse import urlsplit

from .rows import SourceError, blocked

USER_AGENT = "python-data-client/1.0"
RETRY_STATUS = (408, 429, 500, 502, 503, 504)
INTERVAL = 1.0      # seconds between two requests to one host
TIMEOUT = 60.0      # ... without any data
DEADLINE = 300.0    # ... for a whole answer
MAX_WAIT = 300.0    # asked to come back later than this, a source waits for the next day's run


@dataclass
class Response:
    url: str
    body: bytes
    headers: dict[str, str]     # names in lower case

    @property
    def etag(self) -> str:
        return self.headers.get("etag", "").removeprefix("W/").strip('"')

    def text(self) -> str:
        return self.body.decode("utf-8-sig")

    def json(self):
        return json.loads(self.body)


def check_url(url: str) -> None:
    if urlsplit(url).scheme != "https":
        raise SourceError(f"not an https address: {url}")
    if blocked(url):
        raise SourceError(f"a blocked host: {url}")


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Client:
    """get() returns a Response or raises SourceError. The arguments are for the tests."""

    def __init__(self, open_: Optional[Callable] = None, sleep: Callable = time.sleep,
                 clock: Callable = time.monotonic, tries: int = 4):
        self._open = open_ or urllib.request.build_opener(_Redirects).open
        self._sleep, self._clock = sleep, clock
        self.tries = tries
        self._last: dict[str, float] = {}
        self._until = math.inf

    def limit(self, seconds: float) -> None:
        """From now on: every request fails once this many seconds are over, and no wait goes beyond them."""
        self._until = self._clock() + seconds

    def _left(self, url: str, wait: float = 0.0) -> float:
        left = self._until - self._clock()
        if left <= wait:
            raise SourceError(f"{url}: no time left for this source")
        return left

    def get(self, url: str, max_bytes: int = 50_000_000) -> Response:
        check_url(url)
        why, status = "", None
        for attempt in range(1, self.tries + 1):
            self._left(url)
            self._pause(url)
            wait = 2.0 ** attempt
            try:
                return self._once(url, max_bytes)
            except urllib.error.HTTPError as e:
                why, status = f"HTTP {e.code}", e.code
                if e.code not in RETRY_STATUS:
                    raise failed(f"{url}: {why}", status) from e
                asked = asked_wait(e.headers)
                if asked is not None and asked > MAX_WAIT:
                    raise failed(f"{url}: {why}, asked to wait {asked:.0f} s", status) from e
                wait = max(wait, asked or 0.0)
            except (OSError, http.client.HTTPException) as e:   # no connection, cut off, timed out
                why, status = f"{type(e).__name__}: {e}", None
            if attempt < self.tries:
                self._left(f"{url}: {why}", wait)
                self._sleep(wait)
        raise failed(f"{url}: {why} ({self.tries} tries)", status)

    def _pause(self, url: str) -> None:
        host = urlsplit(url).hostname
        if host in self._last:
            left = self._last[host] + INTERVAL - self._clock()
            if left > 0:
                self._sleep(left)
        self._last[host] = self._clock()

    def _once(self, url: str, max_bytes: int) -> Response:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        start, left = self._clock(), self._left(url)
        deadline = min(DEADLINE, left)
        body = bytearray()
        with self._open(req, timeout=min(TIMEOUT, left)) as r:
            while chunk := r.read(65536):
                body += chunk
                if len(body) > max_bytes:
                    raise SourceError(f"{url}: larger than {max_bytes} bytes")
                if self._clock() - start > deadline:
                    raise SourceError(f"{url}: not done after {deadline:.0f} s")
            got = {k.lower(): v for k, v in r.headers.items()}
            # read() does not tell a connection closed halfway from the end
            if "content-length" in got and len(body) != int(got["content-length"]):
                raise http.client.IncompleteRead(b"", int(got["content-length"]) - len(body))
            return Response(r.geturl(), bytes(body), got)


def failed(why: str, status: Optional[int]) -> SourceError:
    error = SourceError(why)
    error.status = status
    return error


def asked_wait(headers) -> Optional[float]:
    """The seconds a refusal asks to wait: Retry-After, or Hugging Face's 'ratelimit: "api";r=0;t=133'."""
    if (wait := retry_after(headers.get("Retry-After"))) is not None:
        return wait
    m = re.search(r"\br=0;t=(\d+)", headers.get("ratelimit") or "")
    return float(m[1]) if m else None


def retry_after(value: Optional[str]) -> Optional[float]:
    """Retry-After in seconds from now: a number of seconds or an HTTP date; None if neither."""
    if not value:
        return None
    if value.strip().isdigit():
        return float(value)
    try:
        when = email.utils.parsedate_to_datetime(value)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())
