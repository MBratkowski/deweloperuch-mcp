"""What one server for many people adds to the D2 policy (D23): bounds on how much it asks
of the service, and when it may go on after a 429.

``HttpClient`` consults it on every request that the cache cannot answer. A program on one
person's computer does not use it: there a STOP lasts until the process ends.
"""

import datetime as dt
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from deweloperuch_mcp.models.errors import LimiterWaitError

MAX_WAITING = 30
"""Requests in progress or waiting for the limiter at once. At about 2 s each the last one
waits a minute; Claude gives up on a tool after 240 s."""

DAILY_REQUESTS = 10_000
"""Requests to the service per UTC day (the limiter alone would let through 86,400)."""

CACHE_TTL = 3600.0
"""Longest a reply stays in the cache of a shared server, instead of ``DEFAULT_TTL``."""

MAX_429_PER_DAY = 3
"""The 429 of a UTC day after which the server stops until a person looks at it: a service
that keeps refusing means it, whatever its ``Retry-After`` says."""

BUSY_RETRY = 60.0
"""Seconds after which a call refused by a full queue may be tried again."""


class SharedUse:
    """The bounds of one shared server; thread-safe. They count from the start of the
    process (a restart begins a new count)."""

    def __init__(
        self,
        *,
        max_waiting: int = MAX_WAITING,
        daily_requests: int = DAILY_REQUESTS,
        max_429_per_day: int = MAX_429_PER_DAY,
        now: Callable[[], dt.datetime] = lambda: dt.datetime.now(dt.UTC),
    ) -> None:
        self._max_waiting = max_waiting
        self._daily_requests = daily_requests
        self._max_429_per_day = max_429_per_day
        self._now = now
        self._lock = threading.Lock()
        self._waiting = 0
        self._day = now().date()
        self._requests = 0
        self._refusals = 0

    @contextmanager
    def place(self) -> Iterator[None]:
        """A place in the queue for one request; ``LimiterWaitError`` when it is full."""
        with self._lock:
            if self._waiting >= self._max_waiting:
                raise LimiterWaitError(
                    "Serwer obsługuje teraz zbyt wiele zapytań naraz; zapytanie nie zostało "
                    "wysłane. Nie ponawiaj od razu: powiedz użytkownikowi, żeby spróbował za "
                    "kilka minut.",
                    wait_seconds=BUSY_RETRY,
                )
            self._waiting += 1
        try:
            yield
        finally:
            with self._lock:
                self._waiting -= 1

    def count_request(self) -> None:
        """Count a request about to be sent; ``LimiterWaitError`` when the day's are used up."""
        with self._lock:
            now = self._today()
            if self._requests >= self._daily_requests:
                midnight = dt.datetime.combine(
                    now.date() + dt.timedelta(days=1), dt.time(), tzinfo=dt.UTC
                )
                raise LimiterWaitError(
                    "Serwer wykorzystał dzienny limit zapytań do deweloperuch.pl; zapytanie "
                    "nie zostało wysłane. Nie ponawiaj: powiedz użytkownikowi, żeby spróbował "
                    "jutro.",
                    wait_seconds=(midnight - now).total_seconds(),
                )
            self._requests += 1

    def may_resume_after_429(self) -> bool:
        """Count a 429; whether requests may go on by themselves when its pause ends."""
        with self._lock:
            self._today()
            self._refusals += 1
            return self._refusals < self._max_429_per_day

    @property
    def waiting(self) -> int:
        return self._waiting

    @property
    def requests_today(self) -> int:
        with self._lock:
            self._today()
            return self._requests

    def _today(self) -> dt.datetime:
        """Now; on a new UTC day the counts start again. Called under the lock."""
        now = self._now()
        if now.date() != self._day:
            self._day, self._requests, self._refusals = now.date(), 0, 0
        return now
