"""HTTP transport to deweloperuch.pl: one GET per call under the D2 policy, plus a cache.

Every call:

- requests only documented read channels (``deweloperuch_mcp.allowlist``), never the
  dumps of D5 nor ``valuation-pdf``; anything else is an ``InvalidInputError`` before
  the cache and the limiter are even looked at;

and every call that is not served from the cache:

- waits for and holds the shared limiter slot (``deweloperuch_mcp.throttle``: 1 request
  at a time, at least 1 s apart, across processes) for the whole exchange, body included;
- sends the one User-Agent (``identity.USER_AGENT``, D9) to ``identity.BASE_URL``;
- records the pause a 429 or 502/503/504 asks for (``http_policy.pause_seconds``) as soon
  as the headers arrive, so it counts even if reading the body fails;
- stops on 401, 403, 429 and Cloudflare challenges (``http_policy.stop_reason``), and
  then for good: the process remembers the first STOP (one latch for every client in
  it) and every later call that would need the network raises it again without
  sending anything (CONTRIBUTING.md: stop and report); only a new process may try again.
  The STOP is latched before the limiter slot is released and checked again inside
  the slot, so a thread waiting for its turn never sends after another one's STOP;
- records that STOP for every other process too (``Slot.stop``, source ``pakiet``),
  before the slot is released; a STOP the headers already show (401, 403, 429,
  ``cf-mitigated``) is latched and recorded before the body is read, so an interrupted
  read cannot lose it. A STOP recorded by any process (also ``recon/``) makes the
  limiter refuse the slot (``StoppedError``), which becomes the same
  ``ServiceBlockedError`` (``RateLimitedError`` while a 429 lasts) and is latched too.
  A 429 ends with its pause; anything else lasts until a person removes the record.
  STOP messages tell a model to stop and report, nothing else (no waiting, no
  restarting, no lifting); times, sources and pauses are in ``detail``;
- never retries and never follows redirects;
- reads a redirect, a 410, and a 404 that is not the service's own "unknown" answer
  (JSON with an ``error``, or a page's flight stream; a removed route answers with the
  Next.js HTML not-found page), as a change of the service (``UnexpectedResponseError``,
  D21), never as unknown data (``_check``);
- reads at most ``max_body_bytes`` (``http_policy.MAX_BODY_BYTES``, dumps are refused,
  D5) within ``BODY_DEADLINE``.

Successful bodies are cached in memory for what is left of their freshness after the
``Age`` they already spent in Cloudflare's cache, at most ``DEFAULT_TTL``, or for
``DEFAULT_TTL`` when Cloudflare serves them past their freshness; on the dictionary and
index routes (``allowlist.LONG_CACHE_PATHS``, D19) at most ``LONG_TTL_MAX``, and for the
whole freshness when served past it (``_ttl``). Only after the caller's ``decode``
accepted them, so a body that does not match the contract (or says "not found") is never
served again from the cache.

A server for many people (``shared``, D23) differs in this: it has a User-Agent of its own,
a longer cache, a bounded queue and a daily number of requests (``shared_use``), and after
a 429 it goes on by itself when the pause has ended, unless the 429s repeat. Every other
STOP lasts until the process ends there too.

Synchronous on purpose: the MCP server (S1b) runs calls with ``asyncio.to_thread``, which
keeps the limiter slot's enter and exit in one thread, as ``RequestLimiter.slot`` requires.
"""

import contextlib
import json
import logging
import math
import re
import threading
import time
import urllib.parse
from collections import OrderedDict
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from types import TracebackType
from typing import Self, TypeVar

import httpx

from deweloperuch_mcp.allowlist import (
    match_api,
    match_dump,
    match_excluded_api,
    match_long_cache,
    match_page,
)
from deweloperuch_mcp.api.http.shared_use import CACHE_TTL, SharedUse
from deweloperuch_mcp.http_policy import (
    MAX_BODY_BYTES,
    PAUSE_AFTER_429,
    body_length,
    content_type,
    is_html,
    pause_seconds,
    stop_cause,
    stop_reason,
)
from deweloperuch_mcp.identity import BASE_URL, SHARED_SERVER_USER_AGENT, USER_AGENT
from deweloperuch_mcp.models.errors import (
    SERVICE_CHANGED,
    InvalidInputError,
    LimiterWaitError,
    NotFoundError,
    RateLimitedError,
    ServiceBlockedError,
    ServiceError,
    SessionClosedError,
    UnexpectedResponseError,
)
from deweloperuch_mcp.retry_after import parse_retry_after
from deweloperuch_mcp.throttle import (
    DEFAULT_MAX_WAIT,
    MAX_DEFER,
    STOP_INSTRUCTION,
    RequestLimiter,
    Slot,
    StoppedError,
    StopRecord,
    WaitTooLongError,
    format_time,
)

T = TypeVar("T")

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Latched:
    """The first STOP of the process: its error and its reason in a few words
    (``http_policy.stop_reason`` or the record's label), repeated by later calls.

    ``ends``: when the pause of a 429 ends (wall clock), ``None`` for a STOP without an end.
    Only a shared server goes on then (``HttpClient._stopped``)."""

    error: ServiceBlockedError
    reason: str
    ends: float | None = None


# The STOP latch of the process: the first STOP of any HttpClient. Read and set under the
# lock; set inside the limiter slot (HttpClient._fetch).
_stop_lock = threading.Lock()
_stop: _Latched | None = None


def _stopped() -> _Latched | None:
    with _stop_lock:
        return _stop


def _latch_stop(error: ServiceBlockedError, reason: str, ends: float | None) -> None:
    """The first STOP stays; a later one may only take its end away or move it further."""
    global _stop
    with _stop_lock:
        if _stop is None:
            _stop = _Latched(error, reason, ends)
        elif _stop.ends is not None:
            _stop = replace(_stop, ends=None if ends is None else max(_stop.ends, ends))


def _release_stop(ended: _Latched) -> None:
    """Forget ``ended``, unless another STOP has replaced it."""
    global _stop
    with _stop_lock:
        if _stop is ended:
            _stop = None


STOP_SOURCE = "pakiet"
"""``source`` of the STOP records this client writes (``recon/`` writes its own names)."""

TIMEOUT = 30.0
"""Seconds for connecting and for each read from the socket (as in ``recon/``)."""

BODY_DEADLINE = 120.0
"""Seconds for reading a body; checked after each chunk."""

RATE_LIMITED = 429

NOT_FOUND = 404
"""The status of what the service does not know, with its own answer (``_says_unknown``),
unless an endpoint says otherwise; any other 404 is a route it no longer has."""

GONE = 410
"""The status of a page the service removed, whatever its media type (``_moved_or_gone``)."""

DEFAULT_TTL = 300.0
"""Longest a reply stays in the in-memory cache (D2), whatever its headers say, except on
``allowlist.LONG_CACHE_PATHS`` (``LONG_TTL_MAX``, D19); also its freshness when
``Cache-Control`` gives neither ``s-maxage`` nor ``max-age``, and, outside those routes,
its TTL when Cloudflare serves it past its freshness."""

LONG_TTL_MAX = 86_400.0
"""Longest a reply of a dictionary or index route (``allowlist.LONG_CACHE_PATHS``) stays in
the in-memory cache, also when Cloudflare serves it past its freshness: 24 h (D19); equal
to the longest ``s-maxage`` observed on these routes (``city-lookup``,
``avg-price-trend/city``, ``statystyki/powiat-map-stats``, ``statystyki/gov-map-stats``:
86400, docs/discovery/endpoints.md [P 2026-10-30], [P 2026-11-01])."""

CACHE_ENTRIES = 256
CACHE_BYTES = 64 * 1024 * 1024
"""Bounds of the in-memory cache; the least recently used entries go first."""

# A service path with an optional query: printable ASCII, already percent-encoded, no
# host (`//...`), no fragment, no spaces.
_TARGET = re.compile(r"/(?!/)[A-Za-z0-9._~!$&'()*+,;=:@/%?-]*")
_S_MAXAGE = re.compile(r'(?:^|,)\s*s-maxage\s*=\s*"?([0-9]+)"?\s*(?:,|$)', re.IGNORECASE)
_MAX_AGE = re.compile(r'(?:^|,)\s*max-age\s*=\s*"?([0-9]+)"?\s*(?:,|$)', re.IGNORECASE)
_NO_CACHE = re.compile(r"(?:^|,)\s*no-(?:store|cache)\s*(?:[,=]|$)", re.IGNORECASE)


@dataclass(frozen=True)
class Reply:
    """A complete 2xx response, as handed to ``decode``."""

    status: int
    headers: httpx.Headers
    body: bytes


@dataclass(frozen=True)
class Problem:
    """Why a body is unusable: the message for people and models, and the detail."""

    message: str
    detail: str


class ResponseCache:
    """In-memory LRU cache of replies with a TTL; thread-safe."""

    def __init__(
        self,
        *,
        max_entries: int = CACHE_ENTRIES,
        max_bytes: int = CACHE_BYTES,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_entries = max_entries
        self._max_bytes = max_bytes
        self._clock = clock
        self._entries: OrderedDict[str, tuple[float, Reply]] = OrderedDict()
        self._bytes = 0
        self._lock = threading.Lock()

    def get(self, key: str) -> Reply | None:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            expires, reply = entry
            if self._clock() >= expires:
                self._remove(key)
                return None
            self._entries.move_to_end(key)
            return reply

    def put(self, key: str, reply: Reply, ttl: float) -> None:
        if ttl <= 0 or len(reply.body) > self._max_bytes:
            return
        with self._lock:
            self._remove(key)
            self._entries[key] = (self._clock() + ttl, reply)
            self._bytes += len(reply.body)
            while len(self._entries) > self._max_entries or self._bytes > self._max_bytes:
                self._remove(next(iter(self._entries)))

    def _remove(self, key: str) -> None:
        entry = self._entries.pop(key, None)
        if entry is not None:
            self._bytes -= len(entry[1].body)


class HttpClient:
    """GETs to deweloperuch.pl through the shared limiter; see the module docstring.

    ``limiter`` defaults to ``RequestLimiter()`` (the lock shared with ``recon/``);
    ``max_wait`` is the longest pause it may impose before a call raises
    ``LimiterWaitError``. ``max_body_bytes`` may only be lowered. ``clock`` (wall clock,
    for ``Retry-After`` dates and the end of a 429) and ``monotonic`` (cache TTL, body
    deadline) are injectable for tests. ``shared``: this process serves many people (D23).
    """

    @staticmethod
    def target(path: str, params: Sequence[tuple[str, str | int]] = ()) -> str:
        """``path?name=value&...`` with every name and value percent-encoded, in the given order.

        The order is kept so the same request always has the same URL (cache keys, and the
        links that repeat a request, ``links.ServicePageLinks``).
        """
        query = urllib.parse.urlencode(
            [(name, str(value)) for name, value in params], quote_via=urllib.parse.quote, safe=""
        )
        return f"{path}?{query}" if query else path

    @staticmethod
    def segment(value: str) -> str:
        """``value`` as one percent-encoded path segment (``/``, ``?``, ``#`` included)."""
        return urllib.parse.quote(value, safe="")

    @staticmethod
    def testing_only_reset_stop() -> None:
        """Forget the process's STOP. Tests only: in production a STOP lasts until the process
        ends (CONTRIBUTING.md: stop and report, never retry)."""
        global _stop
        with _stop_lock:
            _stop = None

    def __init__(  # noqa: PLR0913 - keyword-only limiter, cache and clocks, injected by tests
        self,
        *,
        limiter: RequestLimiter | None = None,
        max_wait: float = DEFAULT_MAX_WAIT,
        max_body_bytes: int = MAX_BODY_BYTES,
        cache: ResponseCache | None = None,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
        shared: SharedUse | None = None,
    ) -> None:
        if not 0 < max_body_bytes <= MAX_BODY_BYTES:
            raise ValueError(
                f"max_body_bytes musi być w zakresie 1..{MAX_BODY_BYTES} (D5: bez zrzutów), "
                f"podano {max_body_bytes!r}"
            )
        self._limiter = limiter if limiter is not None else RequestLimiter()
        self._max_wait = max_wait
        self._max_body_bytes = max_body_bytes
        self._cache = cache if cache is not None else ResponseCache(clock=monotonic)
        self._clock = clock
        self._monotonic = monotonic
        self._shared = shared
        self._user_agent = USER_AGENT if shared is None else SHARED_SERVER_USER_AGENT
        self._http = httpx.Client(
            headers={"User-Agent": self._user_agent},
            follow_redirects=False,
            timeout=httpx.Timeout(TIMEOUT),
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc: BaseException | None,
        _tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    @property
    def closed(self) -> bool:
        return self._http.is_closed

    def stop_reason(self) -> str | None:
        """Why nothing is sent now (a STOP of this process or a recorded one), else ``None``."""
        latched = self._stopped()
        if latched is not None:
            return latched.reason
        status = self._limiter.stop_status()
        if not status.active:
            return None
        return status.stop.label if isinstance(status.stop, StopRecord) else _UNREADABLE_REASON

    def _stopped(self) -> _Latched | None:
        """The STOP in force. On a shared server a 429 is over when its pause ends; the
        limiter still refuses the slot while a record of any process is active."""
        latched = _stopped()
        if self._shared is None or latched is None or latched.ends is None:
            return latched
        if self._clock() < latched.ends:
            return latched
        _release_stop(latched)
        return _stopped()

    def _ends(self, status: int | str, seconds: float | None) -> float | None:
        """When a STOP just received ends: only a 429, and only if the 429s of the day allow it."""
        if self._shared is None or status != RATE_LIMITED or seconds is None:
            return None
        return self._clock() + seconds if self._shared.may_resume_after_429() else None

    def get(
        self,
        target: str,
        *,
        headers: Mapping[str, str],
        decode: Callable[[Reply], T],
        unknown: Collection[int] = (NOT_FOUND,),
    ) -> T:
        """GET ``target`` (path with an encoded query) and ``decode`` the 2xx reply.

        ``unknown``: the statuses that mean the service does not know what was asked for
        (``NotFoundError``); 404 unless the endpoint answers so in another way. A 404 means
        it only where the route lists 404 there and only as the service's own answer
        (``_says_unknown``: JSON with an ``error``, or a page's flight stream). The JSON
        routes list it (the default); a page lists it only when its route opts in,
        ``RscPage(unknown_404=True)``: the two statistics pages [P 2026-10-31]. Any other
        404, and a redirect or a 410, is an ``UnexpectedResponseError``: the service
        changed (D21).

        Served from the cache when a reply for the same target and headers is fresh.
        Raises the errors of ``deweloperuch_mcp.errors``, checked in this order:
        ``InvalidInputError`` for a target off the read allowlist (a bug in the program;
        nothing looked up, nothing sent); ``SessionClosedError`` after ``close()``; then
        the cache; after a STOP anywhere in this process, the same
        ``ServiceBlockedError`` for every call the cache cannot answer. ``decode`` raises
        ``UnexpectedResponseError`` for data that does not match the contract.
        """
        _check_target(target)
        if self._http.is_closed:
            raise SessionClosedError(
                "Sesja z deweloperuch.pl jest już zamknięta, więc zapytanie nie zostało "
                "wysłane. Otwórz nową sesję (Session())."
            )
        sent = {name: value for name, value in headers.items() if name.lower() != "user-agent"}
        sent["User-Agent"] = self._user_agent
        key = "\n".join([target, *sorted(f"{k.lower()}: {v}" for k, v in sent.items())])
        cached = self._cache.get(key)
        if cached is not None:
            return decode(cached)
        stopped = self._stopped()
        if stopped is not None:
            raise _still_stopped(stopped)
        with contextlib.nullcontext() if self._shared is None else self._shared.place():
            reply, ttl = self._fetch(target, sent, unknown)
        value = decode(reply)
        self._cache.put(key, reply, ttl)
        return value

    # --- one request -------------------------------------------------------------------

    def _fetch(
        self, target: str, headers: Mapping[str, str], unknown: Collection[int]
    ) -> tuple[Reply, float]:
        try:
            with self._limiter.slot(max_wait=self._max_wait) as slot:
                # Again in the slot: another thread may have hit a STOP while this one
                # waited for its turn (it latches the STOP before releasing the slot).
                stopped = self._stopped()
                if stopped is not None:
                    raise _still_stopped(stopped)
                if self._shared is not None:
                    self._shared.count_request()
                return self._receive(slot, target, headers, unknown)
        except StoppedError as err:
            # A STOP recorded earlier, maybe by another process; this process's own STOP,
            # if it has one, says more (the first answer, its pause).
            latched = self._stopped()
            if latched is not None:
                raise _still_stopped(latched) from err
            raise self._latch_recorded(err) from err
        except WaitTooLongError as err:
            raise LimiterWaitError(
                f"{err} Zapytanie nie zostało wysłane.", wait_seconds=err.remaining
            ) from err

    def _receive(
        self, slot: Slot, target: str, headers: Mapping[str, str], unknown: Collection[int]
    ) -> tuple[Reply, float]:
        """Send the request in its slot: the reply and its TTL; a STOP is latched and recorded."""
        response, body, problem, pause = self._exchange(slot, target, headers)
        reply = Reply(response.status_code, response.headers, body)
        try:
            _check(target, reply, problem, pause, unknown)
        except ServiceBlockedError as err:
            # Both before the slot is released: the latch for the threads of this
            # process (see above), the record for every other process.
            # A 429 is latched already, with its end (_stop_early).
            why = stop_reason(reply.status, reply.headers, reply.body) or "STOP"
            cause = stop_cause(reply.status, reply.headers, reply.body)
            if cause is None or cause[0] != RATE_LIMITED:
                _latch_stop(err, why, None)
            _record_stop(slot, reply, err)
            raise
        longest = DEFAULT_TTL if self._shared is None else CACHE_TTL
        return reply, _ttl(response.headers, target.split("?", 1)[0], longest)

    def _latch_recorded(self, err: StoppedError) -> ServiceBlockedError:
        """Latch a STOP that a record holds; on a shared server a 429 with its end."""
        blocked = _blocked_by_record(err)
        stop = err.stop
        label = stop.label if isinstance(stop, StopRecord) else _UNREADABLE_REASON
        left = None if self._shared is None else err.seconds_left
        _latch_stop(blocked, label, None if left is None else self._clock() + left)
        return blocked

    def _exchange(
        self, slot: Slot, target: str, headers: Mapping[str, str]
    ) -> tuple[httpx.Response, bytes, Problem | None, float | None]:
        try:
            with self._http.stream("GET", BASE_URL + target, headers=headers) as response:
                pause = self._pause(slot, response)
                self._stop_early(slot, target, response, pause)
                body, problem = self._read_body(response)
        except httpx.HTTPError as err:
            raise ServiceError(
                "Błąd sieci: brak odpowiedzi serwisu deweloperuch.pl. Nic nie ponawiam; "
                "spróbuj później.",
                detail=f"{target}: {err!r}",
            ) from err
        return response, body, problem, pause

    def _stop_early(
        self, slot: Slot, target: str, response: httpx.Response, pause: float | None
    ) -> None:
        """Latch and record a STOP that the status and headers already show, before the body.

        401, 403, 429 and ``cf-mitigated``: an interrupted read of the body (Ctrl+C, SIGTERM,
        a timeout of the caller) must not lose them. A challenge seen only in the HTML comes
        after the body (``_receive``); the record keeps whichever came first. A record that
        cannot be written here is tried again after the body, which reports the failure.
        """
        why = stop_reason(response.status_code, response.headers, b"")
        error = _stop_error(target, response.status_code, response.headers, b"", pause)
        cause = stop_cause(response.status_code, response.headers, b"")
        if why is None or error is None or cause is None:
            return
        # Known: a 403 whose HTML turns out to be a challenge keeps "HTTP 403" here, while the
        # caller then gets "…, challenge Cloudflare"; both STOPs are permanent anyway.
        _latch_stop(error, why, self._ends(cause[0], pause))
        with contextlib.suppress(OSError, ValueError):
            slot.stop(cause[0], cause[1], source=STOP_SOURCE)

    def _pause(self, slot: Slot, response: httpx.Response) -> float | None:
        """Record the pause the response asks for before anything else can fail."""
        asked = parse_retry_after(response.headers.get("retry-after"), self._clock())
        seconds = pause_seconds(response.status_code, asked)
        if seconds is None:
            return None
        try:
            slot.defer(seconds)
        except ValueError:
            return MAX_DEFER  # defer() recorded its cap before refusing the rest
        return seconds

    def _read_body(self, response: httpx.Response) -> tuple[bytes, Problem | None]:
        limit = self._max_body_bytes
        too_big = Problem(
            "Odpowiedź serwisu jest za duża: klient nie pobiera tak dużych danych. Zawęź "
            "zapytanie (filtry, mniejszy zakres).",
            f"ponad {limit} B (zrzut, D5)",
        )
        text = (body_length(response.status_code, response.headers) or "").strip()
        declared = int(text) if text.isascii() and text.isdigit() else None
        if declared is not None and declared > limit:
            return b"", too_big
        chunks: list[bytes] = []
        size = 0
        start = self._monotonic()
        try:
            for chunk in response.iter_bytes():
                chunks.append(chunk)
                size += len(chunk)
                if size > limit:
                    return b"".join(chunks)[:limit], too_big
                if self._monotonic() - start > BODY_DEADLINE:
                    return b"".join(chunks), Problem(
                        f"Serwis odpowiadał za długo (ponad {BODY_DEADLINE:g} s). Nic nie "
                        "ponawiam; spróbuj później.",
                        f"przeczytano {size} B",
                    )
        except httpx.HTTPError as err:
            return b"".join(chunks), Problem(
                "Połączenie z serwisem zostało przerwane w trakcie odpowiedzi. Nic nie "
                "ponawiam; spróbuj później.",
                f"przeczytano {size} B: {err!r}",
            )
        # Content-Length counts bytes on the wire, before Content-Encoding is undone.
        if declared is not None and response.num_bytes_downloaded < declared:
            return b"".join(chunks), Problem(
                "Odpowiedź serwisu jest ucięta. Nic nie ponawiam; spróbuj później.",
                f"{response.num_bytes_downloaded} z {declared} B",
            )
        return b"".join(chunks), None


_PROGRAM_BUG = "Błąd programu (zgłoś go autorom, to nie błąd danych wejściowych): "


def _check_target(target: str) -> None:
    """A documented read channel, checked as the server will see it (D1, D5, CONTRIBUTING.md).

    The adapters build every target, so a violation is a bug in the program; the
    message says so (``InvalidInputError`` without a type of its own).
    """
    if not _TARGET.fullmatch(target):
        raise InvalidInputError(
            f"{_PROGRAM_BUG}nieprawidłowy adres zapytania.",
            detail=(
                "oczekiwano ścieżki serwisu z zakodowanym query (np. /api/cities?q=krak), "
                f"podano {target!r}"
            ),
        )
    path = target.split("?", 1)[0]
    # The allowlist matches the path as written; the server decodes `%2F` and resolves
    # `..`, so such paths could reach something else than what was checked.
    if "%" in path or any(segment in (".", "..") for segment in path.split("/")):
        raise InvalidInputError(
            f"{_PROGRAM_BUG}nieprawidłowy adres zapytania.",
            detail=(
                f"ścieżka {path!r} nie może zawierać kodowania % ani segmentów . i ..: "
                "slugi to zwykłe znaki ASCII"
            ),
        )
    if match_excluded_api(path) is not None or match_dump(path) is not None:
        raise InvalidInputError(
            f"{_PROGRAM_BUG}zapytanie o dane poza zakresem klienta.",
            detail=f"{path} jest poza zakresem klienta (zrzuty D5, valuation-pdf)",
        )
    if match_api(path) is None and match_page(path) is None:
        raise InvalidInputError(
            f"{_PROGRAM_BUG}zapytanie spoza udokumentowanych kanałów odczytu.",
            detail=(
                f"{path} jest spoza allowlisty odczytu (docs/discovery/endpoints.md, pages-rsc.md)"
            ),
        )


def _record_stop(slot: Slot, reply: Reply, error: ServiceBlockedError) -> None:
    """Record the STOP for every process; a failure only goes to ``error.detail``.

    The STOP itself must reach the caller whatever happens to the record.
    """
    cause = stop_cause(reply.status, reply.headers, reply.body)
    if cause is None:  # never: _check stops exactly when stop_cause has a cause
        return
    status, reason = cause
    try:
        slot.stop(status, reason, source=STOP_SOURCE)
    except (OSError, ValueError) as err:
        error.detail = f"{error.detail}; STOP nie został zapisany dla innych procesów: {err!r}"


def _blocked_by_record(stopped: StoppedError) -> ServiceBlockedError:
    """The error of a call refused by an earlier STOP record; nothing was sent.

    The message is the limiter's (no times, no source); they go to ``detail``.
    """
    stop = stopped.stop
    if isinstance(stop, StopRecord):
        detail = f"zapis STOP: {stop.summary()}"
        if stop.pid is not None:
            detail += f", PID {stop.pid}"
        if stop.until is not None:
            detail += f", do {format_time(stop.until)}"
    else:
        detail = f"nieczytelny zapis STOP: {stop.problem}"
    if stopped.seconds_left is not None:  # a 429 that has not ended yet
        return RateLimitedError(str(stopped), stopped.seconds_left, detail=detail)
    return ServiceBlockedError(str(stopped), detail=detail)


_UNREADABLE_REASON = "nieczytelny zapis o wcześniejszym STOP"
"""The reason a later call repeats after a STOP from an unreadable record."""


def _still_stopped(first: _Latched) -> ServiceBlockedError:
    """The error of a call after a STOP: the same type and detail, nothing sent."""
    message = (
        "STOP: seria zapytań do deweloperuch.pl jest już przerwana; zapytanie nie zostało "
        f"wysłane. Powód: {first.reason}. {STOP_INSTRUCTION}"
    )
    error = first.error
    if isinstance(error, RateLimitedError):
        return RateLimitedError(message, error.pause_seconds, detail=error.detail)
    return ServiceBlockedError(message, detail=error.detail)


def _stop_error(
    target: str, status: int, headers: httpx.Headers, body: bytes, pause: float | None
) -> ServiceBlockedError | None:
    """The STOP of an answer (``http_policy.stop_reason``), ``None`` for no STOP.

    The message tells a model only to stop and report: nothing about waiting, restarting
    or lifting anything. The pause of a 429 is in ``pause_seconds`` and, with the target
    and the status, in ``detail``.
    """
    why = stop_reason(status, headers, body)
    if why is None:
        return None
    message = (
        f"STOP: {why}. Klient nie wyśle już żadnego zapytania; inne procesy też zostały "
        f"wstrzymane. {STOP_INSTRUCTION}"
    )
    detail = f"{target}: HTTP {status}"
    if pause is not None:
        detail += f", pauza limitera {math.ceil(pause)} s"
    if status == 429:
        waited = pause if pause is not None else PAUSE_AFTER_429
        return RateLimitedError(message, waited, detail=detail)
    return ServiceBlockedError(message, detail=detail)


def _check(
    target: str,
    reply: Reply,
    problem: Problem | None,
    pause: float | None,
    unknown: Collection[int] = (NOT_FOUND,),
) -> None:
    """Raise for anything but a complete 2xx. STOP first, whatever else is wrong.

    Messages say what happened and what to do; the target, the status and an excerpt of
    the body go to ``detail`` (an answer of the service is not text for a model).
    """
    status = reply.status
    after = "" if pause is None else f" Limiter wstrzyma następne zapytanie o {math.ceil(pause)} s."
    stopped = _stop_error(target, status, reply.headers, reply.body, pause)
    if stopped is not None:
        raise stopped
    if problem is not None:
        raise ServiceError(
            f"{problem.message}{after}", pause, detail=f"{target}: HTTP {status}, {problem.detail}"
        )
    if _moved_or_gone(reply, unknown):
        # D21: the service changed, whatever the tool asked for. One text, without the
        # status (it is in the detail): next to a subject ("Deweloper 'atal': …") a status
        # would read as "this entity is gone".
        raise UnexpectedResponseError(
            "Narzędzie nie może pobrać tych danych, bo serwis przeniósł je w inne miejsce albo "
            "przestał je udostępniać. To nie musi znaczyć, że argumenty są błędne ani że "
            f"szukanego obiektu nie ma. {SERVICE_CHANGED}",
            pause,
            detail=_moved_or_gone_detail(target, reply),
        )
    if status in unknown:
        # The service's own text stays out of the detail too: the route says what was asked
        # for, and the CLI prints the detail for agents to read.
        raise NotFoundError(
            f"Serwis nie zna żądanych danych (HTTP {status}).",
            detail=f"{target}: HTTP {status}, {_media_type(reply)}",
        )
    if not 200 <= status < 300:
        raise ServiceError(
            f"Serwis odpowiedział błędem HTTP {status}. Nic nie ponawiam; spróbuj później.{after}",
            pause,
            detail=f"{target}: {_excerpt(reply.body)}",
        )


def _moved_or_gone(reply: Reply, unknown: Collection[int]) -> bool:
    """A redirect, a 410, or a 404 that is not the route's "unknown" answer: the service
    moved or removed what the client reads (D21). A 404 is that answer only where the route
    lists 404 in ``unknown`` and only in the service's own form (``_says_unknown``); a
    route that does not answer 404 for "unknown" gives one only when it is gone or rebuilt.

    [P 2026-10-29] moved routes answer 308 (the old statistics pages), RSC requests with an
    ``_rsc`` the server does not expect 307; [P 2026-10-30] removed routes answer 404 with
    the Next.js not-found page (endpoints.md section 9) and removed pages 410
    (``/zglos-dewelopera``, pages-rsc.md), whatever their media type.
    """
    status = reply.status
    if 300 <= status < 400 or status == GONE:
        return True
    return status == NOT_FOUND and not (status in unknown and _says_unknown(reply))


def _says_unknown(reply: Reply) -> bool:
    """The service's own answer that it does not know what was asked for: JSON
    (``application/json``) holding an object with an ``error`` text, or a page's flight
    stream (``text/x-component``); media types compared without parameters and case.

    docs/discovery/endpoints.md section 9, as far as it was checked:

    - on the live JSON routes tried an unknown entity is a 404 of the first kind, 3 of 3
      [P 2026-10-30] and 4 of 4 with ``map/offer-snapshot`` [P 2026-10-31] (an investment
      and an RCN building, ``{"error": "Investment not found"}``; a city, ``{"error":
      "Unknown city"}``); on 4 removed routes every request is a 404 with the Next.js HTML
      not-found page, also one that asks for JSON [P 2026-10-30];
    - [P 2026-10-31] "Pages": the statistics pages answer an unknown location with a 404
      of the second kind (``dane-rzadowe`` and ``transakcje``, 2 of 2). The offer lists and
      the developer page answer an unknown city, district or developer with a 200 and
      Next.js's 404 digest instead, which ``RscPage`` reads.

    Only where the route lists 404 in its ``unknown`` statuses does this decide anything
    (``_moved_or_gone``): the JSON routes by default, and of the pages only those that opt
    in, ``RscPage(unknown_404=True)``, the two statistics pages. Elsewhere any 404 is a
    changed service, so a rebuilt offer list cannot read as an unknown city.

    [W] the same section: a 404 with another media type, JSON without an ``error`` text,
    or an HTML 404 on a page route was never seen; it is read as a removed route (D21:
    never as unknown data). [W] the residual risk: a statistics route removed altogether
    might answer a 404 ``text/x-component`` too, and would then read as unknown; the live
    suite after each deploy of the service is the check (D21).
    """
    media = content_type(reply.headers)
    if media == "text/x-component":
        return True
    if media != "application/json":
        return False
    try:
        data = json.loads(reply.body)
    except (ValueError, RecursionError):
        return False
    return isinstance(data, dict) and isinstance(data.get("error"), str)


def _moved_or_gone_detail(target: str, reply: Reply) -> str:
    """The status and what the answer shows of the change: where a redirect points (the
    start of ``Location``, cut like a body); for a 404 or a 410 the media type and the
    start of the body, or only the size of an HTML page (no text for a log)."""
    status = reply.status
    if 300 <= status < 400:
        location = reply.headers.get("location", "?")
        return f"{target}: HTTP {status} -> {_excerpt(location.encode('utf-8', 'replace'))}"
    if is_html(reply.headers, reply.body):
        return f"{target}: HTTP {status}, {_media_type(reply)}, {len(reply.body)} B"
    return f"{target}: HTTP {status}, {_media_type(reply)}, {_excerpt(reply.body) or 'bez treści'}"


def _media_type(reply: Reply) -> str:
    """The media type of a reply for a detail (``http_policy.content_type``)."""
    return content_type(reply.headers) or "bez Content-Type"


def _ttl(headers: httpx.Headers, path: str, longest: float = DEFAULT_TTL) -> float:
    """Seconds the cache may serve a reply of ``path`` (without query).

    Freshness is ``s-maxage`` (Cloudflare's), else ``max-age``, else ``DEFAULT_TTL``; what is left
    is that minus ``Age``, how long the reply already sat in Cloudflare's cache, at most
    ``longest``: ``DEFAULT_TTL`` (D2), more on a shared server (D23). Nothing left (``Age`` at or
    above the freshness): ``DEFAULT_TTL`` (D2, clarification of 2026-10-13: Cloudflare serves such
    a copy, e.g. the GUS page ``polska`` with ``age: 69574`` at ``max-age=28800`` [P 2026-10-13],
    and a repeat within 5 minutes would get it again).

    The dictionary and index routes (``allowlist.LONG_CACHE_PATHS``, D19) are capped at
    ``LONG_TTL_MAX`` instead, so they are not refetched sooner than the service's shared
    cache allows; served past their freshness, they are kept for the freshness itself,
    at most ``LONG_TTL_MAX`` (user, 2026-11-02: Cloudflare serves them so often, e.g.
    ``statystyki/powiat-map-stats`` with ``age`` 112,792 at ``s-maxage=86400``
    [P 2026-11-01]).

    On every route, not cached: ``no-store`` or ``no-cache`` (any case, with or without a
    value), and a freshness of 0 (``max-age=0``: the origin asks for no reuse, as
    ``no-cache``). Unreadable values (not ASCII digits) are ignored. On 1.0 the service
    sent ``max-age=28800`` without ``s-maxage`` for RSC pages and most ``/api/*``
    ([P 2026-10-10]) with an ``Age`` of thousands of seconds, so counting from
    ``s-maxage`` alone left them uncached; on 2.0 every JSON response probed sends an
    ``s-maxage`` of 300 to 86400 s, the pages still only ``max-age``
    (docs/discovery/endpoints.md, [P 2026-10-30], [P 2026-10-31]). ``private`` and
    ``must-revalidate`` are not read: this cache is private to one process.
    """
    control = headers.get("cache-control", "")
    age_text = headers.get("age", "").strip()
    if _NO_CACHE.search(control):
        ttl = 0.0
    else:
        found = _S_MAXAGE.search(control) or _MAX_AGE.search(control)
        fresh = DEFAULT_TTL if found is None else float(found[1])
        age = float(age_text) if age_text.isascii() and age_text.isdigit() else 0.0
        long_cache = match_long_cache(path)
        if fresh <= 0:
            ttl = 0.0
        elif age >= fresh:  # served past its freshness by Cloudflare
            ttl = min(LONG_TTL_MAX, fresh) if long_cache else DEFAULT_TTL  # D19, D2
        else:
            ttl = min(LONG_TTL_MAX if long_cache else longest, fresh - age)
    _log.debug("TTL cache %g s (Cache-Control: %r, Age: %r)", ttl, control, age_text)
    return ttl


def _excerpt(body: bytes, limit: int = 300) -> str:
    """The start of a body on one line, for ``detail`` (never for messages).

    Control characters are escaped where the detail is shown (``consumers.shared.text``).
    """
    text = " ".join(body[: limit * 4].decode("utf-8", "replace").split())
    return text[:limit] + ("…" if len(text) > limit or len(body) > limit * 4 else "")
