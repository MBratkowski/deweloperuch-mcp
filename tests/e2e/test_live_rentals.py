"""Live: ``get_short_term_rentals`` (MCP) and ``deweloperuch stats rentals`` (CLI), 5 live
requests.

One MCP server for the module: Poland with every powiat (2 requests: the page and the
powiats), a city with its districts (1; the powiats from the cache), a district (1), a
refused combination (none) and one CLI run of an unknown place (its own process, 1).
Assertions are about structure, order and consistency, never about today's numbers.
"""

from collections.abc import Iterator

import pytest

from deweloperuch_mcp.identity import BASE_URL
from support.e2e.live import Budget, Call, McpLive, mcp_server, run_cli

pytestmark = pytest.mark.live

TOOL = "get_short_term_rentals"


@pytest.fixture(scope="module")
def mcp(budget: Budget, tmp_path_factory: pytest.TempPathFactory) -> Iterator[McpLive]:
    log = tmp_path_factory.mktemp("mcp-rentals") / "server-stderr.log"
    with mcp_server(log, budget) as server:
        yield server


@pytest.fixture(scope="module")
def poland(mcp: McpLive) -> Call:
    return mcp.call_network(TOOL, location="polska", limit=380)


@pytest.fixture(scope="module")
def warszawa(mcp: McpLive, poland: Call) -> Call:
    return mcp.call_network(TOOL, location="warszawa")


@pytest.mark.smoke("get_short_term_rentals")
def test_the_powiats_add_up_to_poland(poland: Call) -> None:
    data = poland.data
    counts = [place["count"] for place in data["places"]]

    assert poland.sent == 2
    assert (data["name"], data["level"], data["truncated"]) == ("Polska", "country", False)
    assert data["returned"] == data["total"] == len(counts) > 300
    assert counts == sorted(counts, reverse=True)
    assert data["places_measured_on"] == data["measured_on"]
    assert sum(counts) == data["count"]
    days = [measurement["measured_on"] for measurement in data["measurements"]]
    assert days == sorted(set(days)) and len(days) >= 8


def test_a_city_has_its_place_in_poland_and_its_districts(poland: Call, warszawa: Call) -> None:
    data = warszawa.data
    row = next(p for p in poland.data["places"] if p.get("location") == "warszawa")

    assert warszawa.sent == 1
    assert (data["count"], data["position_in_poland"]) == (row["count"], row["rank"])
    assert data["total"] == 18
    assert all(place["district"] for place in data["places"])
    assert data["stats_url"] == f"{BASE_URL}/statystyki/warszawa/najem-krotkoterminowy"


def test_a_district_has_the_count_of_the_list(mcp: McpLive, warszawa: Call) -> None:
    first = warszawa.data["places"][0]
    call = mcp.call_network(TOOL, location=first["location"], district=first["district"])

    assert call.sent == 1
    assert (call.data["parent"], call.data["count"]) == ("Warszawa", first["count"])


def test_a_district_of_a_powiat_is_refused_without_a_request(mcp: McpLive) -> None:
    call = mcp.call(TOOL, location="powiat-tatrzanski", district="Zakopane")

    assert call.sent == 0 and call.error


def test_an_unknown_place_on_the_command_line(
    budget: Budget, tmp_path_factory: pytest.TempPathFactory
) -> None:
    logs = tmp_path_factory.mktemp("cli-rentals")
    run = run_cli(budget, logs, "stats", "rentals", "nieistniejace-miejsce-e2e")

    assert run.code == 7, (run.code, run.stderr)
    assert run.sent == 1
    assert "nie ma danych o najmie krótkoterminowym" in run.stderr
