"""The bounds of a server for many people (D23): ``SharedUse`` and what the client does with it."""

import datetime as dt
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
import respx

from deweloperuch_mcp import identity
from deweloperuch_mcp.api.http.shared_use import CACHE_TTL, SharedUse
from deweloperuch_mcp.api.http.transport import DEFAULT_TTL, HttpClient
from deweloperuch_mcp.models.errors import (
    LimiterWaitError,
    RateLimitedError,
    ServiceBlockedError,
)
from deweloperuch_mcp.throttle import RequestLimiter
from support.fakes.clocks import ServiceTime

START = dt.datetime(2026, 12, 27, 22, 0, tzinfo=dt.UTC)
FIRST = "/api/location-search?q=warszawa"
SECOND = "/api/location-search?q=krakow"
CHALLENGE = b"<html><head><title>Just a moment...</title></head><script>_cf_chl_opt</script></html>"


@pytest.fixture
def time() -> ServiceTime:
    return ServiceTime(START)


@pytest.fixture
def limiter(tmp_path: Path, time: ServiceTime) -> RequestLimiter:
    return RequestLimiter(
        tmp_path / "lock", min_interval=0, clock=time, testing_only_allow_fast_interval=True
    )


@pytest.fixture
def shared(time: ServiceTime) -> SharedUse:
    return SharedUse(max_waiting=2, daily_requests=3, max_429_per_day=2, now=time.date)


@pytest.fixture
def client(limiter: RequestLimiter, shared: SharedUse, time: ServiceTime) -> Iterator[HttpClient]:
    with HttpClient(limiter=limiter, clock=time, monotonic=time, shared=shared) as http:
        yield http


def ask(client: HttpClient, target: str) -> bytes:
    return client.get(target, headers={}, decode=lambda reply: reply.body)


def test_only_the_shared_server_has_the_user_agent_of_a_server(
    client: HttpClient, limiter: RequestLimiter, service: respx.MockRouter
) -> None:
    route = service.get(url__startswith=identity.BASE_URL).respond(200, json={})

    ask(client, FIRST)
    with HttpClient(limiter=limiter) as alone:
        ask(alone, FIRST)

    assert [call.request.headers["User-Agent"] for call in route.calls] == [
        identity.SHARED_SERVER_USER_AGENT,
        identity.USER_AGENT,
    ]


# --- after a STOP --------------------------------------------------------------------------


def test_after_the_pause_of_a_429_requests_go_on(
    client: HttpClient, service: respx.MockRouter, time: ServiceTime
) -> None:
    route = service.get(identity.BASE_URL + FIRST)
    route.side_effect = [
        httpx.Response(429, headers={"Retry-After": "120"}),
        httpx.Response(200, json={}),
    ]

    with pytest.raises(RateLimitedError):
        ask(client, FIRST)
    time.now += 119
    with pytest.raises(RateLimitedError):
        ask(client, FIRST)
    assert client.stop_reason() == "HTTP 429 (limit zapytań)"
    assert route.call_count == 1
    time.now += 2

    assert client.stop_reason() is None
    assert ask(client, FIRST) == b"{}"


def test_repeated_429_of_one_day_stop_the_server_for_good(
    client: HttpClient, service: respx.MockRouter, time: ServiceTime
) -> None:
    route = service.get(identity.BASE_URL + FIRST).respond(429)

    for _ in range(2):
        with pytest.raises(RateLimitedError):
            ask(client, FIRST)
        time.now += 3600
    with pytest.raises(RateLimitedError):
        ask(client, FIRST)

    assert route.call_count == 2
    assert client.stop_reason() is not None


@pytest.mark.parametrize(
    ("status", "headers", "content"),
    [
        (401, {}, b""),
        (403, {}, b""),
        (200, {"Content-Type": "text/html"}, CHALLENGE),
        (429, {"Content-Type": "text/html"}, CHALLENGE),
        (429, {"cf-mitigated": "challenge"}, b""),
    ],
)
def test_any_other_stop_lasts(
    client: HttpClient,
    limiter: RequestLimiter,
    service: respx.MockRouter,
    time: ServiceTime,
    status: int,
    headers: dict[str, str],
    content: bytes,
) -> None:
    route = service.get(identity.BASE_URL + FIRST).respond(status, headers=headers, content=content)

    with pytest.raises(ServiceBlockedError):
        ask(client, FIRST)
    time.now += 7 * 86_400
    limiter.clear_stop()
    with pytest.raises(ServiceBlockedError):
        ask(client, FIRST)

    assert route.call_count == 1
    assert client.stop_reason() is not None


def test_a_429_recorded_by_another_process_ends_too(
    client: HttpClient, limiter: RequestLimiter, service: respx.MockRouter, time: ServiceTime
) -> None:
    service.get(identity.BASE_URL + FIRST).respond(200, json={})
    with limiter.slot() as slot:
        slot.defer(100)
        slot.stop(429, "limit zapytań", source="probe")

    assert client.stop_reason() is not None
    with pytest.raises(RateLimitedError):
        ask(client, FIRST)
    time.now += 101

    assert ask(client, FIRST) == b"{}"


def test_a_program_of_one_person_does_not_go_on_after_a_429(
    limiter: RequestLimiter, service: respx.MockRouter, time: ServiceTime
) -> None:
    route = service.get(identity.BASE_URL + FIRST).respond(429)

    with HttpClient(limiter=limiter, clock=time, monotonic=time) as alone:
        for _ in range(2):
            with pytest.raises(RateLimitedError):
                ask(alone, FIRST)
            time.now += 3600

    assert route.call_count == 1


# --- the queue and the day -----------------------------------------------------------------


def test_a_full_queue_refuses_what_the_cache_cannot_answer(
    client: HttpClient, shared: SharedUse, service: respx.MockRouter
) -> None:
    route = service.get(url__startswith=identity.BASE_URL).respond(200, json={})
    ask(client, FIRST)

    with shared.place(), shared.place():
        assert ask(client, FIRST) == b"{}"
        with pytest.raises(LimiterWaitError, match="zbyt wiele zapytań"):
            ask(client, SECOND)
    ask(client, SECOND)

    assert route.call_count == 2


def test_the_requests_of_a_day_run_out_until_midnight_utc(
    client: HttpClient, service: respx.MockRouter, time: ServiceTime
) -> None:
    route = service.get(url__startswith=identity.BASE_URL).respond(
        200, json={}, headers={"Cache-Control": "no-store"}
    )
    for _ in range(3):
        ask(client, FIRST)

    with pytest.raises(LimiterWaitError, match="dzienny limit") as refused:
        ask(client, FIRST)
    assert refused.value.wait_seconds == 2 * 3600
    assert route.call_count == 3

    time.now += 2 * 3600
    ask(client, FIRST)
    assert route.call_count == 4


# --- the cache -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("control", "kept"),
    [
        ("private, max-age=28800", CACHE_TTL),
        ("public, max-age=28800, s-maxage=600", 600),
        (None, DEFAULT_TTL),
        ("no-store", 0),
    ],
)
def test_replies_are_kept_longer_but_never_past_what_the_service_allows(
    client: HttpClient,
    service: respx.MockRouter,
    time: ServiceTime,
    control: str | None,
    kept: float,
) -> None:
    headers = {} if control is None else {"Cache-Control": control}
    route = service.get(identity.BASE_URL + FIRST).respond(200, json={}, headers=headers)
    ask(client, FIRST)

    if kept:
        time.now += kept - 1
        ask(client, FIRST)
        assert route.call_count == 1
    time.now += 2
    ask(client, FIRST)

    assert route.call_count == 2
