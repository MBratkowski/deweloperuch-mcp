"""The golden cases of the MCP tool ``get_short_term_rentals`` (tests/golden/mcp/<case>.json):
the real pages of 2026-12-25."""

from support.golden.mcp import INJECTED, RENTALS, Case, case
from support.providers.routes.rentals import (
    RENTAL_POWIATS,
    UNKNOWN_PLACE,
    rental_routes,
    rentals_path,
)

CASES: dict[str, Case] = {
    "rentals_polska": case(RENTALS, rental_routes, location="polska", limit=5),
    "rentals_warszawa": case(RENTALS, rental_routes, location="Warszawa", limit=" 3 "),
    "rentals_warszawa_wola": case(
        RENTALS, rental_routes, location="warszawa", district="Wola", limit=None
    ),
    "rentals_powiat_tatrzanski": case(
        RENTALS, rental_routes, location="powiat-tatrzanski", district=""
    ),
    "rentals_powiat_old_measurement": case(RENTALS, rental_routes, location="powiat-zurominski"),
    "rentals_powiat_without_listings": case(RENTALS, rental_routes, location="powiat-mlawski"),
    "rentals_powiat_without_places": case(RENTALS, rental_routes, location="powiat-nowosadecki"),
    "rentals_town": case(RENTALS, rental_routes, location="zakopane"),
    "rentals_unknown_place": case(RENTALS, rental_routes, location=UNKNOWN_PLACE),
    "rentals_unknown_district": case(
        RENTALS, rental_routes, location="warszawa", district="Nieznana"
    ),
    "rentals_district_of_a_powiat": case(RENTALS, location="powiat-pucki", district="Hel"),
    "rentals_location_with_polish_letters": case(RENTALS, location="Kraków"),
    "rentals_limit_381": case(RENTALS, location="polska", limit=381),
    "rentals_500": case(
        RENTALS,
        lambda r: r.get(path=rentals_path("sopot")).respond(500, text=INJECTED),
        location="sopot",
    ),
    "rentals_powiats_another_shape": case(
        RENTALS,
        (rental_routes, lambda r: r.get(RENTAL_POWIATS).respond(200, json={INJECTED: True})),
        location="sopot",
    ),
}
