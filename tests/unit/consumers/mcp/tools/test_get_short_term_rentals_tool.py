"""Tests of ``deweloperuch_mcp.consumers.mcp.tools.get_short_term_rentals_tool``."""

import re

import pytest
import respx
from mcp.server.mcpserver import MCPServer

from deweloperuch_mcp import bootstrap
from support.providers.mcp import call, data, has_null, keys, text
from support.providers.routes.rentals import RENTAL_PAGES, rental_routes

# The MCP server runs behind the SDK's in-memory client: its event loop needs Unix sockets.
pytestmark = pytest.mark.usefixtures("unix_sockets_for_the_event_loop")

TOOL = "get_short_term_rentals"
SIZE_BUDGET = 8_000
"""Characters of a result that fit the model's context comfortably."""
ALL_POWIATS_BUDGET = 60_000
"""The description of ``limit`` says about 55 thousand."""
BACKEND_NAMES = re.compile(r"obiekty|powiaty$|^n$|^first$|hex|href|_rsc|/api/", re.I)


@pytest.mark.parametrize("place", RENTAL_PAGES)
def test_a_result_is_small_and_without_backend_names(
    server: MCPServer[bootstrap.Session], service: respx.MockRouter, place: str
) -> None:
    rental_routes(service)
    location, _, district = place.partition("/")

    result = call(server, TOOL, location=location, district=district or None)

    found = data(result)
    assert len(text(result)) < SIZE_BUDGET
    assert not [key for key in keys(found) if BACKEND_NAMES.search(key)]
    assert not has_null(found)
    assert found["stats_url"].endswith(f"/statystyki/{place}/najem-krotkoterminowy")


def test_every_powiat_in_one_call(
    server: MCPServer[bootstrap.Session], service: respx.MockRouter
) -> None:
    rental_routes(service)

    result = call(server, TOOL, location="polska", limit="380")

    found = data(result)
    assert (found["total"], found["returned"], found["truncated"]) == (374, 374, False)
    assert sum(place["count"] for place in found["places"]) == found["count"]
    assert len(text(result)) < ALL_POWIATS_BUDGET


def test_the_location_of_a_place_is_what_the_next_call_takes(
    server: MCPServer[bootstrap.Session], service: respx.MockRouter
) -> None:
    rental_routes(service)
    poland = data(call(server, TOOL, location="polska"))
    warszawa = data(call(server, TOOL, location=poland["places"][0]["location"]))
    wola = next(place for place in warszawa["places"] if place["name"] == "Wola")

    found = data(call(server, TOOL, location=wola["location"], district=wola["district"]))

    assert (found["name"], found["parent"], found["count"]) == ("Wola", "Warszawa", wola["count"])
    assert (warszawa["count"], warszawa["position_in_poland"]) == (poland["places"][0]["count"], 1)
