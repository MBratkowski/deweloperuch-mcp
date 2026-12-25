"""Contract of ``deweloperuch_mcp.api.adapters.short_term_rentals_api`` with the service's
real answers of 2026-12-25."""

import pytest
import respx

from deweloperuch_mcp.allowlist import match_api, match_page
from deweloperuch_mcp.api.adapters.short_term_rentals_api import (
    RENTAL_POWIATS,
    ShortTermRentalsApi,
)
from deweloperuch_mcp.api.http.transport import HttpClient
from deweloperuch_mcp.models.errors import NotFoundError, UnexpectedResponseError
from deweloperuch_mcp.models.short_term_rentals import RentalLocation
from deweloperuch_mcp.models.values import DistrictName
from deweloperuch_mcp.throttle import RequestLimiter
from deweloperuch_mcp.usecases.ports import ShortTermRentalsSource
from support.providers.error_answers import removed_route
from support.providers.routes.rentals import UNKNOWN_PLACE, rental_routes, rentals_path

WARSZAWA = RentalLocation("warszawa")


def source(limiter: RequestLimiter) -> ShortTermRentalsSource:
    return ShortTermRentalsApi(HttpClient(limiter=limiter))


def test_poland_has_every_powiat_with_the_slugs_of_the_page(
    service: respx.MockRouter, limiter: RequestLimiter
) -> None:
    routes = rental_routes(service)

    poland = source(limiter).country()

    assert (routes["polska"].call_count, routes["powiats"].call_count) == (1, 1)
    assert poland.breakdown is not None and len(poland.breakdown.places) == 376
    slugs = {place.location for place in poland.breakdown.places}
    assert {"warszawa", "powiat-tatrzanski", "powiat-bielski-slaski"} <= slugs


def test_a_district_is_asked_for_by_its_slug(
    service: respx.MockRouter, limiter: RequestLimiter
) -> None:
    route = rental_routes(service)["warszawa/wola"]

    assert source(limiter).place(WARSZAWA, DistrictName("Wola")).name == "Wola"
    request = route.calls.last.request
    assert request.headers["RSC"] == "1" and request.url.query == b"_rsc="


@pytest.mark.parametrize(
    ("location", "district"),
    [(UNKNOWN_PLACE, None), ("warszawa", "Nieznana"), ("warszawa", "- -")],
)
def test_an_unknown_place_is_not_found(
    service: respx.MockRouter, limiter: RequestLimiter, location: str, district: str | None
) -> None:
    rental_routes(service)
    where = None if district is None else DistrictName(district)

    with pytest.raises(NotFoundError):
        source(limiter).place(RentalLocation(location), where)


def test_a_removed_page_is_a_changed_service(
    service: respx.MockRouter, limiter: RequestLimiter
) -> None:
    service.get(path=rentals_path("warszawa")).respond(404, **removed_route())

    with pytest.raises(UnexpectedResponseError):
        source(limiter).place(WARSZAWA, None)


def test_both_channels_are_on_the_allowlist() -> None:
    page = ShortTermRentalsApi.path(WARSZAWA)
    district = ShortTermRentalsApi.path(WARSZAWA, DistrictName("Praga-Południe"))

    assert match_api(RENTAL_POWIATS) == RENTAL_POWIATS
    assert page is not None and match_page(page)
    assert district == rentals_path("warszawa/praga-poludnie") and match_page(district)
