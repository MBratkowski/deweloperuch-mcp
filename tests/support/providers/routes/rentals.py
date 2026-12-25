"""respx routes of the short-term rentals: the real pages and the powiats' counts of
2026-12-25 (tests/fixtures/rsc/rentals_*_20261225.rsc,
tests/fixtures/api/rentals_powiats_20261225.json)."""

import respx

from support.paths import RSC_FIXTURES
from support.providers.routes.offers import RSC_HEADERS
from support.providers.rsc import API_FIXTURES, raw

RENTAL_POWIATS = "/api/statystyki/str/polska"
RENTAL_POWIATS_20261225 = API_FIXTURES / "rentals_powiats_20261225.json"

RENTAL_PAGES = {
    place: RSC_FIXTURES / f"rentals_{name}_20261225.rsc"
    for place, name in {
        "polska": "polska",
        "warszawa": "warszawa",
        "warszawa/wola": "warszawa_wola",
        "powiat-tatrzanski": "powiat_tatrzanski",
        "powiat-zurominski": "powiat_zurominski",
        "powiat-mlawski": "powiat_mlawski",
        "powiat-nowosadecki": "powiat_nowosadecki",
        "sopot": "sopot",
        "zakopane": "zakopane",
    }.items()
}
"""Place -> its real page: the country; a city with districts; a district; a powiat with
its localities, one whose last measurements are missing, one without listings, one without
a list of localities; a city with powiat rights without districts; a town."""

UNKNOWN_PLACE = "nieznane-miejsce-xyz"
UNKNOWN_PLACE_PAGE = RSC_FIXTURES / "rentals_unknown_20261225.rsc"
"""The 404 of ``UNKNOWN_PLACE``."""


def rentals_path(place: str) -> str:
    return f"/statystyki/{place}/najem-krotkoterminowy"


def rental_routes(router: respx.MockRouter) -> dict[str, respx.Route]:
    """Every page of ``RENTAL_PAGES``, the powiats and the 404 of ``UNKNOWN_PLACE`` and of an
    unknown district of Warszawa, byte for byte."""
    routes = {
        place: router.get(path=rentals_path(place)).respond(
            200, content=raw(page), headers=RSC_HEADERS
        )
        for place, page in RENTAL_PAGES.items()
    }
    for unknown in (UNKNOWN_PLACE, "warszawa/nieznana"):
        routes[unknown] = router.get(path=rentals_path(unknown)).respond(
            404, content=raw(UNKNOWN_PLACE_PAGE), headers=RSC_HEADERS
        )
    routes["powiats"] = router.get(path=RENTAL_POWIATS).respond(
        200,
        content=RENTAL_POWIATS_20261225.read_bytes(),
        headers={"Content-Type": "application/json"},
    )
    return routes
